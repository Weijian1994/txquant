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
        self._db_sync_interval = 1.0  # 极大提升实时性：从30秒改为1秒同步一次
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
        # 使用 run_in_executor 在独立线程中运行，避免阻塞 asyncio 事件循环
        loop = asyncio.get_running_loop()
        self._task = loop.run_in_executor(None, self._run_sync)
        logger.info("价格服务 V2 已启动（独立线程模式）")
        
    async def stop(self):
        """停止价格服务"""
        self._running = False
        # 线程模式下无法直接 cancel，只能等待其通过 _running 标志退出
        logger.info("正在停止价格服务 V2...")
        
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
        """添加合约订阅"""
        if symbol not in self._subscribed_symbols:
            self._subscribed_symbols.add(symbol)
            logger.debug(f"添加合约订阅: {symbol}")

    def remove_subscription(self, symbol: str) -> None:
        """移除合约订阅"""
        if symbol in self._subscribed_symbols:
            self._subscribed_symbols.discard(symbol)
            logger.debug(f"移除合约订阅: {symbol}")

    def _run_sync(self):
        """同步运行循环（在独立线程中执行）"""
        from app.api.ws_v2 import is_market_closed
        
        try:
            while self._running:
                # 1. 检查市场状态
                market_closed = is_market_closed()
                
                # 2. 检查持仓状态
                self._check_should_run_sync()
                
                # 3. 定期同步数据库到缓存 (无论 TQSDK 是否连接)
                # 这确保了 UI 至少能显示数据库中的基础数据
                self._sync_to_db_if_needed_sync()
                
                # 如果收盘且无持仓，或者仅仅是收盘
                if market_closed and not self._has_positions:
                    # 获取当前时间，如果离 09:00 或 21:00 很近（例如 5 分钟内），缩短睡眠时间以“预热”
                    from datetime import time as Time
                    now = datetime.now().time()
                    if (Time(8, 55) <= now <= Time(9, 0)) or (Time(20, 55) <= now <= Time(21, 0)):
                        time.sleep(5)
                    else:
                        cache.set("service:status:tqsdk", "sleeping", expire=120)
                        time.sleep(60)
                    continue
                elif market_closed:
                    # 有持仓但已收盘
                    from datetime import time as Time
                    now = datetime.now().time()
                    is_preheating = (Time(8, 55) <= now <= Time(9, 0)) or (Time(20, 55) <= now <= Time(21, 0))
                    if is_preheating:
                        time.sleep(5)
                    else:
                        cache.set("service:status:tqsdk", "market_closed", expire=60)
                        time.sleep(30)
                    
                    # 如果 TQSDK 连着且不是预热阶段，关闭以节省资源
                    if self._tqapi and not is_preheating:
                        try:
                            self._tqapi.close()
                            self._tqapi = None
                            logger.info("市场已收盘且非预热阶段，暂时关闭 TQSDK 连接")
                        except Exception:
                            pass
                    continue

                if not self._has_positions:
                    # 交易时间内但无持仓，睡眠 5 秒
                    # 即使无持仓，也每分钟更新一次状态，表明服务是“空闲待机”而不是“异常断开”
                    current_time_for_status = time.time()
                    if int(current_time_for_status) % 60 < 5:
                        cache.set("service:status:tqsdk", "idle", expire=65)
                    time.sleep(5)
                    continue
                
                # 4. 处理行情订阅（仅在交易时间内且有持仓时）
                if not self._tqapi:
                    if not self._init_tqsdk_sync():
                        # 初始化失败也继续循环，以便执行数据库同步
                        time.sleep(5)
                        continue
                
                # 更新订阅品种
                self._update_subscriptions_sync()
                
                # 等待行情更新（阻塞模式）
                try:
                    if self._tqapi:
                        # 阻塞等待最多 1 秒
                        self._tqapi.wait_update(deadline=time.time() + 1)
                        self._process_price_updates_sync()
                except Exception as e:
                    logger.error(f"TQSDK 等待更新失败: {e}")
                    time.sleep(1)
                
        except Exception as e:
            logger.error(f"价格服务 V2 线程运行错误: {e}")
                
        except Exception as e:
            logger.error(f"价格服务 V2 线程运行错误: {e}")

    def _check_should_run_sync(self):
        """同步版检查是否应该运行"""
        try:
            has_positions = cache.get("service:has_positions")
            if has_positions is not None:
                self._has_positions = has_positions
                return
            
            from app.db import SessionLocal
            from app.models.position import Position
            
            db = SessionLocal()
            try:
                count = db.query(Position).count()
                self._has_positions = count > 0
                cache.set("service:has_positions", self._has_positions, expire=5)
            finally:
                db.close()
        except Exception as e:
            logger.error(f"检查持仓状态失败: {e}")
            self._has_positions = True

    def _init_tqsdk_sync(self) -> bool:
        """同步版初始化 TQSDK"""
        if not TQSDK_AVAILABLE: return False
            
        try:
            from app.config import settings
            account_id = settings.future_sim_account_id
            password = settings.future_sim_password
            
            if account_id and password:
                start_time = time.time()
                logger.info(f"正在初始化 TQSDK 价格服务 (账号: {account_id})...")
                
                try:
                    import os
                    os.environ['HTTP_PROXY'] = ''; os.environ['HTTPS_PROXY'] = ''
                    
                    self._tqauth = TqAuth(account_id, password)
                    self._tqapi = TqApi(auth=self._tqauth)
                    
                    cache.set("service:status:tqsdk", "connected", expire=30)
                    logger.info(f"TQSDK 价格服务初始化成功！耗时: {time.time() - start_time:.2f}s")
                except Exception as e:
                    logger.error(f"TQSDK 认证初始化失败: {e}")
                    cache.set("service:status:tqsdk", "error", expire=30)
                    if self._tqapi:
                        try: self._tqapi.close()
                        except: pass
                        self._tqapi = None
                    return False
            else:
                return False
            return True
        except Exception as e:
            logger.error(f"TQSDK 核心初始化异常: {e}")
            return False

    def _update_subscriptions_sync(self):
        """同步版更新订阅"""
        try:
            symbols = self._get_symbols_to_subscribe_sync()
            if not self._tqapi: return
            
            for symbol in symbols - self._subscribed_symbols:
                try:
                    tqsdk_symbol = self._format_tqsdk_symbol(symbol)
                    self._tqapi.get_quote(tqsdk_symbol)
                    logger.info(f"订阅行情: {symbol} -> {tqsdk_symbol}")
                except Exception as e:
                    logger.error(f"订阅行情失败 {symbol}: {e}")
            
            self._subscribed_symbols = symbols
        except Exception as e:
            logger.error(f"更新订阅失败: {e}")

    def _get_symbols_to_subscribe_sync(self) -> Set[str]:
        """同步版获取订阅品种"""
        try:
            position_symbols = cache.get("position:symbols")
            if position_symbols: return set(position_symbols)
            
            from app.db import SessionLocal
            from app.models.position import Position
            db = SessionLocal()
            try:
                positions = db.query(Position.symbol).all()
                syms = [p.symbol for p in positions]
                cache.set("position:symbols", syms, expire=60)
                return set(syms)
            finally:
                db.close()
        except Exception as e:
            logger.error(f"获取订阅品种失败: {e}")
            return set()

    def _process_price_updates_sync(self):
        """同步版处理价格更新"""
        if not self._tqapi: return
        
        # 检查市场状态，调整缓存过期时间
        from datetime import datetime, time as Time
        now = datetime.now()
        current_time = now.time()
        
        # 定义交易时间范围
        day_start1 = Time(9, 0, 0)
        day_end1 = Time(11, 30, 0)
        day_start2 = Time(13, 30, 0)
        day_end2 = Time(15, 0, 0)
        night_start = Time(21, 0, 0)
        night_end = Time(2, 30, 0)
        
        # 判断是否处于交易时间
        market_open = False
        # 日盘时间判断
        if (day_start1 <= current_time <= day_end1) or (day_start2 <= current_time <= day_end2):
            market_open = True
        # 夜盘时间判断（跨越午夜）
        # 夜盘时间：21:00-24:00 或 00:00-02:30
        elif night_start <= current_time or current_time <= night_end:
            market_open = True
        
        # 根据市场状态设置缓存过期时间
        if market_open:
            price_expire = 10  # 交易时间：10秒过期
        else:
            price_expire = 300  # 收盘后：5分钟过期
        
        for symbol in self._subscribed_symbols:
            try:
                tqsdk_symbol = self._format_tqsdk_symbol(symbol)
                quote = self._tqapi.get_quote(tqsdk_symbol)
                if quote and hasattr(quote, 'last_price') and quote.last_price is not None:
                    price = float(quote.last_price)
                    if price == price: # 排除 NaN
                        price_data = {"price": price, "timestamp": time.time(), "source": "TQSDK", "symbol": symbol}
                        cache.set(f"price:{symbol}", price_data, expire=price_expire)
                        
                        # 同时存一份简洁代码的 Key，确保兼容性
                        symbol_code = symbol.split('.')[-1] if '.' in symbol else symbol
                        if symbol_code != symbol:
                            cache.set(f"price:{symbol_code}", price_data, expire=price_expire)
                            
                        cache.publish("price:updates", price_data)
            except Exception as e:
                logger.debug(f"处理价格更新失败 {symbol}: {e}")

    def _sync_to_db_if_needed_sync(self):
        """同步版定期同步数据库"""
        current_time = time.time()
        
        # 检查市场状态，调整同步频率
        from datetime import datetime, time as Time
        now = datetime.now()
        current_time_obj = now.time()
        
        # 定义交易时间范围
        day_start1 = Time(9, 0, 0)
        day_end1 = Time(11, 30, 0)
        day_start2 = Time(13, 30, 0)
        day_end2 = Time(15, 0, 0)
        night_start = Time(21, 0, 0)
        night_end = Time(2, 30, 0)
        
        # 判断是否处于交易时间
        market_open = False
        # 日盘时间判断
        if (day_start1 <= current_time_obj <= day_end1) or (day_start2 <= current_time_obj <= day_end2):
            market_open = True
        # 夜盘时间判断（跨越午夜）
        # 夜盘时间：21:00-24:00 或 00:00-02:30
        elif night_start <= current_time_obj or current_time_obj <= night_end:
            market_open = True
        
        # 根据市场状态调整同步频率
        if market_open:
            sync_interval = 1.0  # 交易时间：1秒同步一次
        else:
            sync_interval = 30.0  # 收盘后：30秒同步一次
        
        if current_time - self._last_db_sync < sync_interval: return
        try:
            self._sync_positions_to_db_sync()
            self._last_db_sync = current_time
        except Exception as e:
            logger.error(f"同步到数据库失败: {e}")

    def _sync_positions_to_db_sync(self):
        """同步版同步持仓价格到数据库"""
        from app.db import SessionLocal
        from app.models.account import Account
        from sqlalchemy import text
        db = SessionLocal()
        try:
            positions = db.execute(text("SELECT id, user_id, symbol, direction, volume, entry_price, current_price, unrealized_pnl, market, mode, fee, created_at FROM positions")).fetchall()
            if not positions: return
            
            position_updates, user_pnl, user_positions = [], {}, {}
            
            for pos in positions:
                id, user_id, symbol, direction, volume, entry_price, current_price, unrealized_pnl, market, mode, fee, created_at = pos
                symbol_code = symbol.split('.')[1] if '.' in symbol else symbol
                price_data = cache.get(f"price:{symbol_code}")
                
                if price_data and "price" in price_data:
                    price = price_data["price"]
                    from app.services.trading_rules import TradingRules
                    multiplier = TradingRules.get_multiplier(symbol_code)
                    new_unrealized_pnl = 0.0
                    if entry_price:
                        if direction == "long" or direction == 1:
                            new_unrealized_pnl = (price - entry_price) * volume * multiplier
                        else:
                            new_unrealized_pnl = (entry_price - price) * volume * multiplier
                    
                    net_unrealized_pnl = new_unrealized_pnl - (fee or 0.0)
                    user_pnl[user_id] = user_pnl.get(user_id, 0.0) + net_unrealized_pnl
                    # 使用字典格式，便于SQLAlchemy批量执行
                    position_updates.append({
                        "price": price, 
                        "unrealized_pnl": net_unrealized_pnl, 
                        "id": id
                    })
                    
                    # 格式化时间，处理 datetime 或 str 类型
                    formatted_created_at = None
                    if created_at:
                        if hasattr(created_at, 'isoformat'):
                            formatted_created_at = created_at.isoformat()
                        else:
                            formatted_created_at = str(created_at)

                    if user_id not in user_positions: user_positions[user_id] = {}
                    user_positions[user_id][str(id)] = {
                        "symbol": symbol_code, "direction": direction if isinstance(direction, str) else ("long" if direction == 1 else "short"),
                        "volume": volume, "entry_price": entry_price, "current_price": price, "unrealized_pnl": net_unrealized_pnl,
                        "fee": fee or 0.0, "market": market or "future", "mode": mode or "sim",
                        "created_at": formatted_created_at
                    }
                else:
                    # 格式化时间，处理 datetime 或 str 类型
                    formatted_created_at = None
                    if created_at:
                        if hasattr(created_at, 'isoformat'):
                            formatted_created_at = created_at.isoformat()
                        else:
                            formatted_created_at = str(created_at)

                    # 如果没有最新价，也要保留现有持仓到缓存，否则 WebSocket 会看到空列表
                    if user_id not in user_positions: user_positions[user_id] = {}
                    user_positions[user_id][str(id)] = {
                        "symbol": symbol_code, "direction": direction if isinstance(direction, str) else ("long" if direction == 1 else "short"),
                        "volume": volume, "entry_price": entry_price, "current_price": current_price, "unrealized_pnl": unrealized_pnl,
                        "fee": fee or 0.0, "market": market or "future", "mode": mode or "sim",
                        "created_at": formatted_created_at
                    }
                    # 同时也要把这个持仓的盈亏加到 user_pnl，确保汇总不归零
                    user_pnl[user_id] = user_pnl.get(user_id, 0.0) + (unrealized_pnl or 0.0)
            
            # 批量更新数据库持仓价格
            if position_updates:
                # 使用批量更新语句，减少数据库交互次数
                update_query = text("""
                UPDATE positions 
                SET current_price = :price, unrealized_pnl = :unrealized_pnl 
                WHERE id = :id
                """)
                # 批量执行更新
                db.execute(update_query, position_updates)
            
            # 更新账户汇总 (数据库 + 缓存)
            for user_id, floating_pnl in user_pnl.items():
                account = db.query(Account).filter(Account.user_id == user_id).first()
                if account:
                    static_balance = account.static_balance or 100000.0
                    total_asset = static_balance + floating_pnl
                    realized_pnl = account.realized_pnl or 0.0
                    account.today_pnl = realized_pnl + floating_pnl
                    account.total_asset = total_asset
                    # 缓存账户汇总
                    cache.set(f"account:{user_id}", {
                        "total_asset": total_asset, 
                        "static_balance": static_balance, 
                        "today_pnl": account.today_pnl, 
                        "realized_pnl": realized_pnl, 
                        "floating_pnl": floating_pnl
                    }, expire=60)
            
            # 更新持仓缓存 (Hash Set)
            for user_id, positions_data in user_positions.items():
                cache.hsetall(f"positions:{user_id}", positions_data)
                cache.expire(f"positions:{user_id}", 60)
                
            db.commit()
            if position_updates:
                logger.info(f"同步完成，更新 {len(position_updates)} 个持仓价格")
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
