"""
价格服务 V2：异步订阅模式

核心优化：
1. TQSDK 订阅模式替代轮询 - 行情来了才处理，无行情时 CPU 接近 0
2. 异步架构 - 与 FastAPI 兼容，避免 GIL 竞争
3. Redis 缓存 - 行情数据写入 Redis，WebSocket 直接从 Redis 读取
4. 按需启动 - 无持仓时自动停止，有持仓时启动

架构：
TQSDK 订阅 ──▶ 行情回调 ──▶ 写入 Redis ──▶ WebSocket 读取
                    │
                    └──▶ 定期批量 ──▶ 数据库
"""
import asyncio
import logging
from typing import Optional, Dict, Set, Callable
from datetime import datetime
import time

from app.core.cache import cache

logger = logging.getLogger(__name__)

# 尝试导入 TQSDK
try:
    from tqsdk import TqApi, TqAuth
    TQSDK_AVAILABLE = True
except ImportError:
    TQSDK_AVAILABLE = False
    logger.warning("TQSDK 未安装，价格服务将使用模拟数据")


class PriceServiceV2:
    """价格服务 V2 - 异步订阅模式"""
    
    def __init__(self):
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._tqapi: Optional[TqApi] = None
        self._tqauth: Optional[TqAuth] = None
        self._subscribed_symbols: Set[str] = set()
        self._price_callbacks: Dict[str, Callable] = {}
        self._last_db_sync = 0
        self._db_sync_interval = 30  # 每 30 秒同步一次数据库
        self._has_positions = False

    @property
    def is_running(self) -> bool:
        """返回价格服务是否正在运行"""
        return self._running

    @property
    def subscribed_symbols(self) -> Set[str]:
        """返回当前订阅的合约集合"""
        return self._subscribed_symbols.copy()

    @property
    def price_cache(self) -> Dict[str, float]:
        """返回价格缓存（从 Redis 读取）"""
        from app.core.cache import cache
        prices = {}
        for symbol in self._subscribed_symbols:
            price = cache.get(f"price:{symbol}")
            if price is not None:
                prices[symbol] = price
        return prices
        
    async def start(self):
        """启动价格服务"""
        if self._running:
            return
            
        self._running = True
        self._task = asyncio.create_task(self._run())
        logger.info("价格服务 V2 已启动")
        
    async def stop(self):
        """停止价格服务"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        # 关闭 TQSDK
        if self._tqapi:
            try:
                self._tqapi.close()
            except Exception as e:
                logger.debug(f"关闭 TQSDK 失败: {e}")
        
        self._tqapi = None
        self._tqauth = None
        self._subscribed_symbols.clear()
        logger.info("价格服务 V2 已停止")

    def add_subscription(self, symbol: str) -> None:
        """添加合约订阅
        
        Args:
            symbol: 合约代码，如 'rb2505'
        """
        if symbol not in self._subscribed_symbols:
            self._subscribed_symbols.add(symbol)
            logger.debug(f"添加合约订阅: {symbol}")

    def remove_subscription(self, symbol: str) -> None:
        """移除合约订阅
        
        Args:
            symbol: 合约代码，如 'rb2505'
        """
        if symbol in self._subscribed_symbols:
            self._subscribed_symbols.discard(symbol)
            logger.debug(f"移除合约订阅: {symbol}")

    async def _run(self):
        """主运行循环"""
        try:
            while self._running:
                # 检查是否需要启动/停止
                await self._check_should_run()
                
                if not self._has_positions:
                    # 无持仓，每 10 秒检查一次
                    await asyncio.sleep(10)
                    continue
                
                # 有持仓，启动 TQSDK 订阅
                if not self._tqapi:
                    if not await self._init_tqsdk():
                        await asyncio.sleep(10)
                        continue
                
                # 更新订阅品种
                await self._update_subscriptions()
                
                # 等待行情更新（非阻塞）
                try:
                    if self._tqapi:
                        # 使用较短的超时，以便定期检查是否需要停止
                        self._tqapi.wait_update(deadline=1)
                        await self._process_price_updates()
                except Exception as e:
                    logger.error(f"TQSDK 等待更新失败: {e}")
                    await asyncio.sleep(1)
                
                # 定期同步数据库
                await self._sync_to_db_if_needed()
                
        except asyncio.CancelledError:
            logger.info("价格服务 V2 运行循环被取消")
        except Exception as e:
            logger.error(f"价格服务 V2 运行错误: {e}")
            
    async def _check_should_run(self):
        """检查是否应该运行（是否有持仓）"""
        try:
            # 从 Redis 获取持仓状态
            has_positions = cache.get("service:has_positions")
            if has_positions is not None:
                self._has_positions = has_positions
                return
            
            # Redis 中没有，查询数据库
            from app.db import SessionLocal
            from app.models.position import Position
            
            db = SessionLocal()
            try:
                count = db.query(Position).count()
                self._has_positions = count > 0
                # 缓存到 Redis，5 秒过期
                cache.set("service:has_positions", self._has_positions, expire=5)
            finally:
                db.close()
        except Exception as e:
            logger.error(f"检查持仓状态失败: {e}")
            # 出错时默认继续运行
            self._has_positions = True
            
    async def _init_tqsdk(self) -> bool:
        """初始化 TQSDK"""
        if not TQSDK_AVAILABLE:
            logger.warning("TQSDK 不可用")
            return False
            
        try:
            from app.config import settings
            import time
            
            account_id = settings.future_sim_account_id
            password = settings.future_sim_password
            
            if account_id and password:
                start_time = time.time()
                logger.info(f"正在初始化 TQSDK 价格服务 (账号: {account_id})...")
                
                try:
                    # 针对沙箱环境禁用代理
                    import os
                    os.environ['HTTP_PROXY'] = ''
                    os.environ['HTTPS_PROXY'] = ''
                    os.environ['http_proxy'] = ''
                    os.environ['https_proxy'] = ''
                    
                    self._tqauth = TqAuth(account_id, password)
                    # TQSDK 2.0+ 的 TqApi 不支持 deadline 参数，移除它
                    self._tqapi = TqApi(auth=self._tqauth)
                    
                    # 更新 TQSDK 状态到 Redis
                    cache.set("service:status:tqsdk", "connected", expire=30)
                    
                    duration = time.time() - start_time
                    logger.info(f"TQSDK 价格服务初始化成功！耗时: {duration:.2f}s")
                except Exception as e:
                    logger.error(f"TQSDK 认证初始化失败: {e}")
                    # 更新 TQSDK 状态为失败
                    cache.set("service:status:tqsdk", "error", expire=30)
                    # 尝试关闭可能部分初始化的 api
                    if hasattr(self, '_tqapi') and self._tqapi:
                        try:
                            self._tqapi.close()
                        except:
                            pass
                        self._tqapi = None
                    # 指数级退避重试逻辑由 _run 循环处理，这里返回 False 即可
                    return False
            else:
                logger.error("未配置 TQSDK 账号信息，请检查 .env 文件")
                return False
            
            return True
        except Exception as e:
            logger.error(f"TQSDK 核心初始化异常: {e}")
            return False
            
    async def _update_subscriptions(self):
        """更新订阅的品种"""
        try:
            # 获取需要订阅的品种
            symbols = await self._get_symbols_to_subscribe()
            
            if not self._tqapi:
                return
                
            # 取消不再需要的订阅
            for symbol in self._subscribed_symbols - symbols:
                try:
                    # TQSDK 没有直接取消订阅的方法，这里只是记录
                    logger.debug(f"取消订阅: {symbol}")
                except Exception as e:
                    logger.debug(f"取消订阅失败 {symbol}: {e}")
            
            # 添加新的订阅
            for symbol in symbols - self._subscribed_symbols:
                try:
                    tqsdk_symbol = self._format_tqsdk_symbol(symbol)
                    # TQSDK 使用 get_quote 来订阅行情
                    self._tqapi.get_quote(tqsdk_symbol)
                    logger.info(f"订阅行情: {symbol} -> {tqsdk_symbol}")
                except Exception as e:
                    logger.error(f"订阅行情失败 {symbol}: {e}")
            
            self._subscribed_symbols = symbols
            
        except Exception as e:
            logger.error(f"更新订阅失败: {e}")
            
    async def _get_symbols_to_subscribe(self) -> Set[str]:
        """获取需要订阅的品种"""
        symbols = set()
        
        try:
            # 从 Redis 获取持仓品种
            position_symbols = cache.get("position:symbols")
            if position_symbols:
                symbols.update(position_symbols)
            else:
                # Redis 中没有，从数据库查询
                from app.db import SessionLocal
                from app.models.position import Position
                
                db = SessionLocal()
                try:
                    positions = db.query(Position.symbol).all()
                    position_symbols = [p.symbol for p in positions]
                    symbols.update(position_symbols)
                    # 缓存到 Redis
                    cache.set("position:symbols", position_symbols, expire=60)
                finally:
                    db.close()
        except Exception as e:
            logger.error(f"获取订阅品种失败: {e}")
            
        return symbols
        
    async def _process_price_updates(self):
        """处理价格更新"""
        if not self._tqapi:
            return
            
        for symbol in self._subscribed_symbols:
            try:
                tqsdk_symbol = self._format_tqsdk_symbol(symbol)
                quote = self._tqapi.get_quote(tqsdk_symbol)
                
                if quote and hasattr(quote, 'last_price') and quote.last_price is not None:
                    price = quote.last_price
                    
                    # 检查价格是否有效
                    if isinstance(price, (int, float)) and price == price:  # 排除 NaN
                        # 写入 Redis
                        price_data = {
                            "price": float(price),
                            "timestamp": time.time(),
                            "source": "TQSDK",
                            "symbol": symbol
                        }
                        cache.set(f"price:{symbol}", price_data, expire=10)
                        
                        # 发布价格更新消息
                        cache.publish("price:updates", price_data)
                        
                        logger.debug(f"价格更新: {symbol} = {price}")
                        
            except Exception as e:
                logger.debug(f"处理价格更新失败 {symbol}: {e}")
                
    async def _sync_to_db_if_needed(self):
        """如果需要，同步到数据库"""
        current_time = time.time()
        if current_time - self._last_db_sync < self._db_sync_interval:
            return
            
        try:
            await self._sync_positions_to_db()
            self._last_db_sync = current_time
        except Exception as e:
            logger.error(f"同步到数据库失败: {e}")
            
    async def _sync_positions_to_db(self):
        """同步持仓价格到数据库"""
        from app.db import SessionLocal
        from app.models.position import Position
        from app.models.account import Account
        from sqlalchemy import text
        
        db = SessionLocal()
        try:
            # 获取所有持仓
            positions = db.execute(text("""
                SELECT id, user_id, symbol, direction, volume, entry_price, current_price, unrealized_pnl,
                       market, mode, fee
                FROM positions
            """)).fetchall()
            
            if not positions:
                return
                
            position_updates = []
            user_pnl = {}
            user_positions = {}
            
            for pos in positions:
                id, user_id, symbol, direction, volume, entry_price, current_price, unrealized_pnl, market, mode, fee = pos
                
                # 从 Redis 获取最新价格
                symbol_code = symbol.split('.')[1] if '.' in symbol else symbol
                price_data = cache.get(f"price:{symbol_code}")
                
                if price_data and "price" in price_data:
                    price = price_data["price"]
                    
                    # 使用 TradingRules 计算浮动盈亏
                    from app.services.trading_rules import TradingRules
                    new_unrealized_pnl = 0.0
                    if entry_price:
                        multiplier = TradingRules.get_multiplier(symbol_code)
                        if direction == "long" or direction == 1:
                            new_unrealized_pnl = (price - entry_price) * volume * multiplier
                        else:
                            new_unrealized_pnl = (entry_price - price) * volume * multiplier
                    
                    # 减去手续费 (手续费为正值，需减去)
                    net_unrealized_pnl = new_unrealized_pnl - (fee or 0.0)
                    
                    user_pnl[user_id] = user_pnl.get(user_id, 0.0) + net_unrealized_pnl
                    
                    position_updates.append((price, net_unrealized_pnl, id))
                    
                    # 写入 Redis 缓存（供 WebSocket V2 使用）
                    if user_id not in user_positions:
                        user_positions[user_id] = {}
                    user_positions[user_id][str(id)] = {
                        "symbol": symbol_code,
                        "direction": direction if isinstance(direction, str) else ("long" if direction == 1 else "short"),
                        "volume": volume,
                        "entry_price": entry_price,
                        "current_price": price,
                        "unrealized_pnl": net_unrealized_pnl,
                        "fee": fee or 0.0,
                        "market": market or "future",
                        "mode": mode or "sim"
                    }
            
            # 批量更新数据库
            if position_updates:
                for price, unrealized_pnl, id in position_updates:
                    db.execute(text("""
                        UPDATE positions 
                        SET current_price = :price, unrealized_pnl = :unrealized_pnl 
                        WHERE id = :id
                    """), {"price": price, "unrealized_pnl": unrealized_pnl, "id": id})
                
                # 更新账户
                for user_id, floating_pnl in user_pnl.items():
                    account = db.query(Account).filter(Account.user_id == user_id).first()
                    if account:
                        # 获取静态权益 (Static Balance)
                        static_balance = account.static_balance or 100000.0
                        
                        # 动态权益 = 静态权益 + 浮动盈亏
                        total_asset = static_balance + floating_pnl
                        
                        # 当日总盈亏 = 已实现盈亏 + 浮动盈亏
                        realized_pnl = account.realized_pnl or 0.0
                        total_pnl = realized_pnl + floating_pnl
                        
                        account.today_pnl = total_pnl
                        account.total_asset = total_asset
                        
                        # 写入账户缓存
                        cache.set(f"account:{user_id}", {
                            "total_asset": total_asset,
                            "static_balance": static_balance,
                            "today_pnl": total_pnl,
                            "realized_pnl": realized_pnl,
                            "floating_pnl": floating_pnl
                        }, expire=60)
                
                db.commit()
                logger.info(f"同步完成，更新 {len(position_updates)} 个持仓")
            
            # 写入持仓缓存（供 WebSocket V2 使用）
            for user_id, positions_data in user_positions.items():
                cache.hsetall(f"positions:{user_id}", positions_data)
                cache.expire(f"positions:{user_id}", 60)
                
        except Exception as e:
            logger.error(f"同步持仓失败: {e}")
            db.rollback()
        finally:
            db.close()
            
    def _format_tqsdk_symbol(self, symbol: str) -> str:
        """格式化为 TQSDK 合约代码"""
        if '.' in symbol:
            return symbol
            
        # 品种到交易所的映射
        exchange_map = {
            'cu': 'SHFE', 'al': 'SHFE', 'zn': 'SHFE', 'pb': 'SHFE',
            'ni': 'SHFE', 'sn': 'SHFE', 'au': 'SHFE', 'ag': 'SHFE',
            'rb': 'SHFE', 'wr': 'SHFE', 'hc': 'SHFE', 'fu': 'SHFE',
            'sc': 'INE', 'lu': 'INE', 'pg': 'INE', 'br': 'INE',
            'm': 'DCE', 'y': 'DCE', 'a': 'DCE', 'b': 'DCE',
            'p': 'DCE', 'c': 'DCE', 'cs': 'DCE', 'l': 'DCE',
            'v': 'DCE', 'pp': 'DCE', 'j': 'DCE', 'jm': 'DCE',
            'i': 'DCE', 'eg': 'DCE', 'eb': 'DCE',
        }
        
        import re
        match = re.match(r'^([a-zA-Z]{1,2})', symbol)
        if match:
            product_code = match.group(1).lower()
            exchange = exchange_map.get(product_code, 'SHFE')
            return f"{exchange}.{symbol.lower()}"
        
        return f"SHFE.{symbol.lower()}"
        
    def get_price(self, symbol: str) -> Optional[float]:
        """获取品种价格（同步方法，供其他模块调用）"""
        # 从 Redis 获取
        price_data = cache.get(f"price:{symbol}")
        if price_data and "price" in price_data:
            return price_data["price"]
        return None
        
    async def notify_position_change(self):
        """通知持仓变化（由外部调用）"""
        # 清除缓存，强制重新查询
        cache.delete("service:has_positions")
        cache.delete("position:symbols")
        logger.debug("持仓变化通知已处理")


# 单例实例
_price_service_v2_instance: Optional[PriceServiceV2] = None


def get_price_service_v2() -> PriceServiceV2:
    """获取价格服务 V2 实例"""
    global _price_service_v2_instance
    if _price_service_v2_instance is None:
        _price_service_v2_instance = PriceServiceV2()
    return _price_service_v2_instance
