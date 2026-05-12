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
    from tqsdk import TqApi, TqAuth, TqAccount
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
        self._tqsdk_fail_count = 0
        self._tqsdk_next_retry_at = 0.0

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
        from app.core.cache_utils import get_cache
        prices = {}
        for symbol in self._subscribed_symbols:
            price_data = get_cache("price", symbol=symbol)
            if price_data is not None and isinstance(price_data, dict) and "price" in price_data:
                prices[symbol] = price_data["price"]
        return prices
        
    async def start(self):
        """启动价格服务"""
        if self._running:
            return
            
        self._running = True
        
        # 使用 threading.Thread 运行，比 run_in_executor 更适合长期运行的 TQSDK 任务
        import threading
        self._thread = threading.Thread(target=self._run_sync, name="PriceServiceV2", daemon=True)
        self._thread.start()
        logger.info("价格服务 V2 已通过独立线程启动")
        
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
        logger.info("价格服务 V2 线程开始运行循环")
        
        # 初始标记为连接中，防止前端看到 disconnected
        cache.set("service:status:tqsdk", "initializing", expire=30)
        
        from app.services.trading_rules import TradingRules
        
        try:
            while self._running:
                logger.debug("价格服务 V2 线程循环开始")
                # 更新心跳，证明线程还在跑
                cache.set("service:heartbeat:price", time.time(), expire=30)
                
                # 1. 检查市场状态
                market_closed = TradingRules.is_market_closed()
                logger.debug(f"市场状态: {'收盘' if market_closed else '开盘'}")
                
                # 2. 检查持仓状态
                self._check_should_run_sync()
                logger.debug(f"持仓状态: {self._has_positions}")
                
                # 3. 核心：优先执行数据库同步 (无论 TQSDK 是否连接)
                # 这样即使 TQSDK 连不上，UI 至少能显示最后一次记录的价格，且公式是正确的
                self._sync_to_db_if_needed_sync()
                logger.debug("数据库同步完成")
                
                # 4. 处理收盘逻辑
                if market_closed:
                    logger.info("处理收盘逻辑")
                    # 无论是否有持仓，都启动 TQSDK 并更新价格数据
                    if not self._tqapi:
                        logger.info("初始化 TQSDK")
                        self._init_tqsdk_sync()
                    
                    if self._tqapi:
                        logger.info("更新订阅品种")
                        self._update_subscriptions_sync()
                        # 检查合约到期情况
                        self._check_contract_expiry()
                        # 即使在休市期间，也调用 wait_update 以确保 TQSDK 内部状态同步
                        try:
                            logger.info("等待 TQSDK 更新")
                            self._tqapi.wait_update(deadline=time.time() + 0.5)
                            logger.info("处理价格更新")
                            self._process_price_updates_sync()
                        except Exception as e:
                            logger.warning(f"TQSDK 等待更新失败: {e}")
                    
                    # 优化休市期间的睡眠时间
                    from datetime import datetime, time as Time
                    now_dt = datetime.now()
                    weekday = now_dt.weekday()
                    now_time = now_dt.time()
                    
                    # 默认休市更新间隔
                    sleep_time = 10 # 默认 10 秒
                    
                    # 深夜或周末进入“深睡”模式，30秒更新一次
                    if weekday >= 5 or (Time(3, 0) <= now_time <= Time(8, 30)):
                        sleep_time = 30
                        logger.info(f"市场处于深睡时段 (周末或深夜)，价格更新频率降低至 {sleep_time}s")
                    # 午休或临近开盘，15秒更新一次
                    elif Time(11, 30) <= now_time <= Time(13, 0):
                        sleep_time = 15
                        logger.info(f"市场处于午休时段，价格更新频率降低至 {sleep_time}s")
                    
                    logger.info(f"休市期间睡眠 {sleep_time} 秒")
                    time.sleep(sleep_time)
                    continue

                # 无论是否有持仓，都启动 TQSDK 并更新价格数据
                if not self._tqapi:
                    # 注意：_init_tqsdk_sync 内部有超时和重试逻辑，但依然可能阻塞几秒
                    logger.info("初始化 TQSDK")
                    now_ts = time.time()
                    if now_ts < self._tqsdk_next_retry_at:
                        time.sleep(min(5, max(0.0, self._tqsdk_next_retry_at - now_ts)))
                        continue
                    if not self._init_tqsdk_sync():
                        self._tqsdk_fail_count = int(self._tqsdk_fail_count) + 1
                        backoff = min(300, 5 * (2 ** min(self._tqsdk_fail_count, 6)))
                        try:
                            import random
                            backoff = backoff + random.uniform(0.0, 1.0)
                        except Exception:
                            pass
                        self._tqsdk_next_retry_at = time.time() + backoff
                        logger.warning(f"TQSDK 初始化失败，将在 {int(backoff)} 秒后重试")
                        time.sleep(min(5, backoff))
                        continue
                    self._tqsdk_fail_count = 0
                    self._tqsdk_next_retry_at = 0.0
                
                # 更新订阅品种
                logger.info("更新订阅品种")
                self._update_subscriptions_sync()
                # 检查合约到期情况
                self._check_contract_expiry()
                
                # 等待行情更新（阻塞模式）
                try:
                    if self._tqapi:
                        # 阻塞等待最多 1 秒
                        logger.info("等待 TQSDK 更新")
                        self._tqapi.wait_update(deadline=time.time() + 1)
                        logger.info("处理价格更新")
                        self._process_price_updates_sync()
                except Exception as e:
                    logger.warning(f"TQSDK 等待更新失败: {e}")
                    # 尝试重新连接 TQSDK
                    logger.info("尝试重新连接 TQSDK...")
                    try:
                        if self._tqapi:
                            self._tqapi.close()
                        self._tqapi = None
                        self._init_tqsdk_sync()
                    except Exception as re_e:
                        logger.warning(f"TQSDK 重新连接失败: {re_e}")
                    time.sleep(1)
                
                # 执行数据一致性检查
                try:
                    from app.services.data_consistency_service import get_data_consistency_service
                    consistency_service = get_data_consistency_service()
                    logger.info("执行数据一致性检查")
                    consistency_service.check_data_consistency()
                except Exception as e:
                    logger.warning(f"执行数据一致性检查失败: {e}")
                
                logger.info("价格服务 V2 线程循环结束")

        except Exception as e:
            logger.error(f"价格服务 V2 线程运行错误: {e}")
            import traceback
            logger.error(f"价格服务 V2 线程运行错误堆栈: {traceback.format_exc()}")

    def _check_should_run_sync(self):
        """同步版检查是否应该运行"""
        try:
            from app.core.cache_utils import get_cache, set_cache
            has_positions = get_cache("has_positions")
            if has_positions is not None:
                self._has_positions = has_positions
                return
            
            from app.db import SessionLocal
            from sqlalchemy import text
            
            db = SessionLocal()
            try:
                count = int(db.execute(text("SELECT COUNT(*) FROM positions")).scalar() or 0)
                self._has_positions = count > 0
                set_cache("has_positions", self._has_positions)
            finally:
                db.close()
        except Exception as e:
            logger.error(f"检查持仓状态失败: {e}")
            self._has_positions = True

    def _init_tqsdk_sync(self) -> bool:
        """同步版初始化 TQSDK"""
        if not TQSDK_AVAILABLE: 
            cache.set("service:status:tqsdk", "missing_library", expire=60)
            logger.warning("TQSDK 库未安装，无法初始化价格服务")
            return False
            
        try:
            from app.config import settings

            from app.core.runtime_settings import get_price_service_mode, get_tqsdk_td_url_override

            mode = str(get_price_service_mode() or "auto").lower()
            tq_future_company = settings.tq_future_company
            tq_auth_username = settings.effective_tq_auth_username
            tq_auth_password = settings.effective_tq_auth_password

            sim_account_id = settings.future_sim_account_id
            sim_password = settings.future_sim_password
            real_account_id = settings.future_real_account_id
            real_password = settings.future_real_password

            sim_ready = bool(sim_account_id and sim_password)
            real_ready = bool(tq_future_company and tq_auth_username and tq_auth_password and real_account_id and real_password)

            if mode == "off":
                logger.info("Price service tqsdk disabled")
                cache.set("service:status:tqsdk", "disabled", expire=60)
                return False
            if mode not in {"auto", "sim", "real"}:
                logger.warning(f"Invalid price_service_mode: {mode}, fallback to auto")
                mode = "auto"

            if mode == "real":
                use_real = True
            elif mode == "sim":
                use_real = False
            else:
                use_real = True if real_ready else False

            if use_real and not real_ready:
                logger.warning("TQSDK 实盘价格服务配置不完整")
                cache.set("service:status:tqsdk", "misconfigured_real", expire=60)
                return False
            if (not use_real) and (not sim_ready):
                logger.warning("TQSDK 模拟价格服务配置不完整")
                cache.set("service:status:tqsdk", "misconfigured_sim", expire=60)
                return False

            future_account_id = real_account_id if use_real else sim_account_id
            future_password = real_password if use_real else sim_password
            logger.debug(f"TQSDK 初始化配置: 授权用户={tq_auth_username}, 期货公司={tq_future_company}, 账户={future_account_id}")

            if use_real:
                start_time = time.time()
                logger.info(f"正在初始化 TQSDK 实盘价格服务 (期货公司: {tq_future_company}, 账号: {future_account_id})...")
                cache.set("service:status:tqsdk", "connecting", expire=30)

                try:
                    import os
                    if getattr(settings, "disable_proxy_for_tqsdk", False):
                        os.environ['HTTP_PROXY'] = ''
                        os.environ['HTTPS_PROXY'] = ''
                        logger.debug("已清除代理设置")

                    from tqsdk import TqAccount, TqAuth, TqApi

                    logger.debug("正在创建 TqAccount 和 TqAuth")
                    td_url_override = str(get_tqsdk_td_url_override() or "").strip() or None
                    tq_account = TqAccount(tq_future_company, future_account_id, future_password, td_url=td_url_override)
                    tq_auth = TqAuth(tq_auth_username, tq_auth_password)

                    logger.debug("正在初始化 TqApi")
                    kwargs = {"auth": tq_auth, "web_gui": False}
                    try:
                        import inspect
                        sig = inspect.signature(TqApi.__init__)
                        if "connect_timeout" in sig.parameters:
                            kwargs["connect_timeout"] = int(getattr(settings, "tqsdk_connect_timeout_seconds", 30) or 30)
                    except Exception:
                        pass
                    self._tqapi = TqApi(tq_account, **kwargs)

                    logger.debug("正在等待 TQSDK 连接建立")
                    self._tqapi.wait_update(deadline=time.time() + 5)

                    cache.set("service:status:tqsdk", "connected", expire=30)
                    logger.info(f"TQSDK 实盘价格服务初始化成功！耗时: {time.time() - start_time:.2f}s")
                except Exception as e:
                    logger.warning(f"TQSDK 实盘认证初始化失败: {e}")
                    cache.set("service:status:tqsdk", f"error: {str(e)[:50]}", expire=30)
                    if self._tqapi:
                        try:
                            self._tqapi.close()
                            logger.debug("已关闭 TQSDK 连接")
                        except Exception:
                            pass
                        self._tqapi = None
                    return False
            else:
                start_time = time.time()
                logger.info(f"正在初始化 TQSDK 模拟价格服务 (账号: {future_account_id})...")
                cache.set("service:status:tqsdk", "connecting", expire=30)

                try:
                    import os
                    if getattr(settings, "disable_proxy_for_tqsdk", False):
                        os.environ['HTTP_PROXY'] = ''
                        os.environ['HTTPS_PROXY'] = ''
                        logger.debug("已清除代理设置")

                    from tqsdk import TqAuth, TqApi

                    logger.debug("正在创建 TqAuth")
                    self._tqauth = TqAuth(future_account_id, future_password)
                    logger.debug("正在初始化 TqApi")
                    self._tqapi = TqApi(auth=self._tqauth, web_gui=False)

                    logger.debug("正在等待 TQSDK 连接建立")
                    self._tqapi.wait_update(deadline=time.time() + 5)

                    cache.set("service:status:tqsdk", "connected", expire=30)
                    logger.info(f"TQSDK 模拟价格服务初始化成功！耗时: {time.time() - start_time:.2f}s")
                except Exception as e:
                    logger.warning(f"TQSDK 模拟认证初始化失败: {e}")
                    cache.set("service:status:tqsdk", f"error: {str(e)[:50]}", expire=30)
                    if self._tqapi:
                        try:
                            self._tqapi.close()
                            logger.debug("已关闭 TQSDK 连接")
                        except Exception:
                            pass
                        self._tqapi = None
                    return False
            return True
        except Exception as e:
            logger.error(f"TQSDK 核心初始化异常: {e}")
            import traceback
            logger.debug(f"TQSDK 初始化异常堆栈: {traceback.format_exc()}")
            cache.set("service:status:tqsdk", "exception", expire=30)
            return False

    def _update_subscriptions_sync(self):
        """同步版更新订阅"""
        try:
            symbols = self._get_symbols_to_subscribe_sync()
            if not self._tqapi: return
            
            for symbol in symbols - self._subscribed_symbols:
                try:
                    tqsdk_symbol = self._format_tqsdk_symbol(symbol)
                    # 订阅实时报价
                    self._tqapi.get_quote(tqsdk_symbol)
                    # 预先订阅 1 分钟 K 线，以便在休市期间或实时报价无效时快速获取最后成交价
                    self._tqapi.get_kline_serial(tqsdk_symbol, 60, data_length=1)
                    logger.info(f"订阅行情和K线: {symbol} -> {tqsdk_symbol}")
                except Exception as e:
                    logger.error(f"订阅行情失败 {symbol}: {e}")
            
            self._subscribed_symbols = symbols
        except Exception as e:
            logger.error(f"更新订阅失败: {e}")

    def _get_symbols_to_subscribe_sync(self) -> Set[str]:
        """同步版获取订阅品种"""
        try:
            from app.core.cache_utils import get_cache, set_cache
            position_symbols = get_cache("position_symbols")
            if position_symbols: return set(position_symbols)
            
            from app.db import SessionLocal
            from app.models.position import Position
            db = SessionLocal()
            try:
                positions = db.query(Position.symbol).all()
                syms = [p.symbol for p in positions]
                
                # 如果没有持仓，从策略配置获取品种
                if not syms:
                    from app.models.strategy import Strategy
                    strategy = db.query(Strategy).first()
                    if strategy and strategy.config:
                        config = strategy.config
                        if isinstance(config, str):
                            import json
                            try:
                                config = json.loads(config)
                            except:
                                config = {}
                        if isinstance(config, dict):
                            symbols_config = config.get("symbols", [])
                            if symbols_config:
                                # 从策略配置中提取品种代码
                                configured_syms = []
                                for s in symbols_config:
                                    if isinstance(s, dict) and "code" in s:
                                        configured_syms.append(s["code"])
                                if configured_syms:
                                    syms = configured_syms
                                    logger.info(f"无持仓，使用策略配置的品种进行行情订阅: {syms}")
                
                # 如果仍然没有品种，使用主力连续合约（永不过期）
                if not syms:
                    # 使用主力连续合约 KQ.m@SHFE.ag，自动跟踪当前主力，不会过期
                    syms = ["KQ.m@SHFE.ag"]  # 白银主力连续合约
                    logger.info("无持仓且无策略配置，使用主力连续合约进行行情订阅")
                
                set_cache("position_symbols", syms)
                return set(syms)
            finally:
                db.close()
        except Exception as e:
            logger.error(f"获取订阅品种失败: {e}")
            # 异常时优先使用缓存，缓存为空时使用主力连续合约
            cached_symbols = get_cache("position_symbols")
            if cached_symbols:
                return set(cached_symbols)
            # 缓存也为空时，使用主力连续合约，永不过期
            return {"KQ.m@SHFE.ag"}  # 白银主力连续合约

    def _is_market_open(self) -> bool:
        """判断当前是否处于交易时间"""
        from datetime import datetime, time as Time
        now = datetime.now()
        weekday = now.weekday()
        current_time = now.time()
        
        # 定义交易时间范围
        day_start1 = Time(9, 0, 0)
        day_end1 = Time(11, 30, 0)
        day_start2 = Time(13, 30, 0)
        day_end2 = Time(15, 0, 0)
        night_start = Time(21, 0, 0)
        night_end = Time(2, 30, 0)
        
        # 周六、周日全天休市（周五夜盘延续到周六02:30）
        if weekday == 5:  # 周六
            if current_time <= night_end:
                return True  # 周五夜盘延续
            return False  # 周六白天休市
        if weekday == 6:  # 周日
            return False
        
        # 周五交易时间（日盘 + 夜盘跨越午夜）
        if weekday == 4:  # 周五
            # 周五夜盘：21:00-次日02:30
            if current_time >= night_start or current_time <= night_end:
                return True
            # 周五日盘
            if (day_start1 <= current_time <= day_end1) or (day_start2 <= current_time <= day_end2):
                return True
            return False
        
        # 周一到周四
        # 日盘时间
        if (day_start1 <= current_time <= day_end1) or (day_start2 <= current_time <= day_end2):
            return True
        # 夜盘时间（跨越午夜）
        if current_time >= night_start or current_time <= night_end:
            return True
        
        return False
    
    def _parse_contract_expiry(self, symbol: str) -> datetime:
        """解析合约到期日期
        
        Args:
            symbol: 合约代码，如 ag2608
            
        Returns:
            datetime: 到期日期
        """
        import re
        from datetime import datetime
        
        # 提取合约月份，格式为 YYMM
        match = re.search(r'\d{4}$', symbol)
        if not match:
            # 如果无法解析，返回一个未来的日期
            return datetime(datetime.now().year + 2, 12, 31)
        
        expiry_str = match.group(0)
        year = 2000 + int(expiry_str[:2])  # 26 -> 2026
        month = int(expiry_str[2:])  # 08 -> 8
        
        # 假设合约在月份的最后一个交易日到期
        # 这里简化处理，使用月份的最后一天
        from calendar import monthrange
        last_day = monthrange(year, month)[1]
        
        return datetime(year, month, last_day)
    
    def _is_contract_expiring_soon(self, symbol: str, days_threshold: int = 30) -> bool:
        """检测合约是否即将到期
        
        Args:
            symbol: 合约代码
            days_threshold: 到期阈值（天数）
            
        Returns:
            bool: 是否即将到期
        """
        from datetime import datetime, timedelta
        
        try:
            expiry_date = self._parse_contract_expiry(symbol)
            current_date = datetime.now()
            days_until_expiry = (expiry_date - current_date).days
            
            return days_until_expiry <= days_threshold
        except Exception as e:
            logger.error(f"检测合约到期失败 {symbol}: {e}")
            return False
    
    def _get_next_contract(self, symbol: str) -> str:
        """获取下一个合约
        
        Args:
            symbol: 当前合约代码
            
        Returns:
            str: 下一个合约代码
        """
        import re
        
        # 提取合约基础代码和到期月份
        match = re.search(r'([a-zA-Z]+)(\d{4})$', symbol)
        if not match:
            return symbol
        
        base_code = match.group(1)
        expiry_str = match.group(2)
        year = int(expiry_str[:2])
        month = int(expiry_str[2:])
        
        # 计算下一个月份
        month += 1
        if month > 12:
            month = 1
            year += 1
        
        # 生成新的合约代码
        new_expiry = f"{year:02d}{month:02d}"
        return f"{base_code}{new_expiry}"
    
    def _check_contract_expiry(self):
        """检查所有订阅合约的到期情况"""
        try:
            expiring_symbols = []
            for symbol in self._subscribed_symbols:
                if self._is_contract_expiring_soon(symbol):
                    expiring_symbols.append(symbol)
            
            for symbol in expiring_symbols:
                logger.warning(f"合约即将到期: {symbol}")
                # 自动切换到下一个合约
                new_symbol = self._get_next_contract(symbol)
                logger.info(f"自动切换合约: {symbol} -> {new_symbol}")
                
                # 移除旧合约，添加新合约
                self.remove_subscription(symbol)
                self.add_subscription(new_symbol)
                
                # 更新缓存
                from app.core.cache_utils import set_cache
                current_symbols = list(self._subscribed_symbols)
                set_cache("position_symbols", current_symbols)
        except Exception as e:
            logger.error(f"检查合约到期失败: {e}")
    
    def _process_price_updates_sync(self):
        """同步版处理价格更新"""
        start_time = time.time()
        if not self._tqapi:
            # TQSDK未初始化，尝试从缓存获取数据
            logger.debug("TQSDK未初始化，尝试从缓存获取数据")
            self._process_price_updates_from_cache()
            return
        
        # 检查市场状态，调整缓存过期时间
        market_open = self._is_market_open()
        logger.debug(f"市场状态: {'交易时间' if market_open else '非交易时间'}")
        
        # 导入缓存工具
        from app.core.cache_utils import set_cache, delete_cache_with_dependencies, get_cache
        # 显式声明 cache 为全局变量
        global cache
        
        processed_count = 0
        success_count = 0
        
        for symbol in self._subscribed_symbols:
            try:
                tqsdk_symbol = self._format_tqsdk_symbol(symbol)
                quote = None
                price = 0.0
                source = "none"
                
                logger.debug(f"处理品种 {symbol} 的价格更新")
                
                # 1. 尝试获取TQSDK行情数据
                try:
                    quote = self._tqapi.get_quote(tqsdk_symbol)
                    logger.debug(f"获取TQSDK行情成功 {symbol}")
                except Exception as e:
                    logger.debug(f"获取TQSDK行情失败 {symbol}: {e}")
                
                open_price = None
                if quote is not None and hasattr(quote, "open"):
                    try:
                        open_price = float(quote.open)
                        if not (open_price == open_price and open_price > 0):
                            open_price = None
                    except Exception:
                        open_price = None
                
                # 2. 优先尝试实时最新价
                if quote and hasattr(quote, 'last_price'):
                    try:
                        price = float(quote.last_price)
                        if price == price and price > 0:
                            source = "TQSDK_QUOTE"
                            logger.debug(f"从TQSDK获取实时价格 {symbol}: {price}")
                    except Exception as e:
                        logger.debug(f"处理TQSDK最新价失败 {symbol}: {e}")
                
                # 3. 如果实时价无效 (NaN/0)，尝试从预订阅的 K 线中提取
                if not (price == price and price > 0):
                    try:
                        # 尝试获取最近的 1 分钟收盘价
                        klines = self._tqapi.get_kline_serial(tqsdk_symbol, 60, data_length=1)
                        if klines is not None and len(klines) > 0:
                            # 只有当 close 字段有效时才使用
                            k_price = float(klines.close.iloc[-1])
                            if k_price == k_price and k_price > 0:
                                price = k_price
                                source = "TQSDK_KLINE"
                                # 只有在日志等级为 INFO 时才打印，避免刷屏
                                logger.info(f"合约 {symbol} 最新价通过 K 线获取成功: {price}")
                    except Exception as e:
                        logger.debug(f"通过 K 线获取 {symbol} 价格失败: {e}")

                # 4. 如果还是无效，尝试昨收/昨结作为最后兜底
                if not (price == price and price > 0) and quote:
                    try:
                        alt_price = float(quote.pre_settlement) if hasattr(quote, 'pre_settlement') else 0.0
                        if not (alt_price == alt_price and alt_price > 0):
                            alt_price = float(quote.last_price_yesterday) if hasattr(quote, 'last_price_yesterday') else 0.0
                        
                        if alt_price == alt_price and alt_price > 0:
                            price = alt_price
                            source = "TQSDK_SETTLEMENT"
                            logger.info(f"合约 {symbol} 实时/K线均无效，使用昨收/昨结作为兜底: {price}")
                    except Exception as e:
                        logger.debug(f"获取昨收/昨结失败 {symbol}: {e}")

                # 5. 如果 TQSDK 完全失效，尝试从缓存中获取之前的价格
                if not (price == price and price > 0):
                    try:
                        cached_price = get_cache("price", symbol=symbol)
                        if cached_price and "price" in cached_price:
                            price = cached_price["price"]
                            source = "CACHE"
                            logger.info(f"合约 {symbol} TQSDK 数据无效，使用缓存价格: {price}")
                    except Exception as e:
                        logger.debug(f"从缓存获取价格失败 {symbol}: {e}")

                # 6. 如果缓存也失效，尝试从数据库获取
                if not (price == price and price > 0):
                    try:
                        from app.db import SessionLocal
                        from app.models.instrument import Instrument
                        db = SessionLocal()
                        try:
                            # 提取品种代码
                            symbol_code = symbol.split('.')[-1] if '.' in symbol else symbol
                            # 从数据库获取最新价格
                            instrument = db.query(Instrument).filter(
                                Instrument.symbol == symbol_code,
                                Instrument.is_active == True
                            ).first()
                            if instrument and instrument.last_price:
                                price = instrument.last_price
                                source = "DATABASE"
                                logger.info(f"合约 {symbol} 缓存也无效，使用数据库价格: {price}")
                        finally:
                            db.close()
                    except Exception as e:
                        logger.debug(f"从数据库获取价格失败 {symbol}: {e}")

                # 7. 写入缓存并发布更新
                logger.info(f"处理品种 {symbol} 的价格: {price}, 来源: {source}")
                if price == price and price > 0:
                    try:
                        price_data = {"price": price, "open": open_price, "timestamp": time.time(), "source": source, "symbol": symbol, "market_open": market_open}
                        # 使用统一的缓存工具设置价格缓存
                        result1 = set_cache("price", price_data, symbol=symbol)
                        logger.info(f"设置缓存 {symbol} 结果: {result1}, 缓存键: data:price:{symbol}")
                        
                        # 同时存一份简洁代码的 Key，确保兼容性
                        symbol_code = symbol.split('.')[-1] if '.' in symbol else symbol
                        if symbol_code != symbol:
                            result2 = set_cache("price", price_data, symbol=symbol_code)
                            logger.info(f"设置缓存 {symbol_code} 结果: {result2}, 缓存键: data:price:{symbol_code}")
                            
                        # 使依赖于价格的缓存失效
                        delete_cache_with_dependencies("price", symbol=symbol)
                        if symbol_code != symbol:
                            delete_cache_with_dependencies("price", symbol=symbol_code)
                            
                        cache.publish("price:updates", price_data)
                        success_count += 1
                        logger.info(f"成功处理品种 {symbol} 的价格更新: {price} (来源: {source})")
                    except Exception as e:
                        logger.error(f"写入缓存或发布更新失败 {symbol}: {e}")
                else:
                    logger.debug(f"合约 {symbol} 暂无任何有效价格数据 (last_price={quote.last_price if quote else 'N/A'})")
                processed_count += 1
            except Exception as e:
                logger.error(f"处理价格更新失败 {symbol}: {e}")
                import traceback
                logger.debug(f"处理价格更新异常堆栈: {traceback.format_exc()}")
                # 尝试从缓存获取并发布
                self._fallback_to_cache(symbol)
        
        process_time = time.time() - start_time
        logger.debug(f"价格更新处理完成，共处理 {processed_count} 个品种，成功 {success_count} 个，耗时 {process_time:.2f} 秒")
                
    def _process_price_updates_from_cache(self):
        """当TQSDK未初始化时，从缓存处理价格更新"""
        try:
            from app.core.cache_utils import get_cache
            for symbol in self._subscribed_symbols:
                # 从缓存获取价格
                cached_price = get_cache("price", symbol=symbol)
                if cached_price and "price" in cached_price:
                    # 重新发布缓存的价格数据
                    cache.publish("price:updates", cached_price)
                    logger.debug(f"从缓存发布价格更新: {symbol} = {cached_price['price']}")
        except Exception as e:
            logger.error(f"从缓存处理价格更新失败: {e}")
            
    def _fallback_to_cache(self, symbol: str):
        """当处理价格更新失败时，回退到缓存"""
        try:
            from app.core.cache_utils import get_cache
            # 从缓存获取价格
            cached_price = get_cache("price", symbol=symbol)
            if cached_price and "price" in cached_price:
                # 重新发布缓存的价格数据
                cache.publish("price:updates", cached_price)
                logger.debug(f"回退到缓存: {symbol} = {cached_price['price']}")
        except Exception as e:
            logger.error(f"回退到缓存失败 {symbol}: {e}")

    def _sync_to_db_if_needed_sync(self):
        """同步版定期同步数据库"""
        current_time = time.time()
        
        # 检查市场状态，调整同步频率
        market_open = self._is_market_open()
        
        # 根据市场状态调整同步频率
        from app.config import settings
        if market_open:
            sync_interval = settings.trading_hours_sync_interval  # 交易时间：从配置文件读取
        else:
            sync_interval = settings.market_closed_sync_interval  # 收盘后：从配置文件读取
        
        if current_time - self._last_db_sync < sync_interval: return
        try:
            self._sync_positions_to_db_sync()
            self._last_db_sync = current_time
        except Exception as e:
            logger.error(f"同步到数据库失败: {e}")
            
    def _sync_positions_to_db_sync(self):
        """同步版同步持仓价格到数据库"""
        start_time = time.time()
        from app.db import SessionLocal
        from app.models.account import Account
        from sqlalchemy import text
        db = SessionLocal()
        try:
            # 优化：只查询有持仓的用户，减少数据量
            positions = db.execute(text("SELECT id, user_id, symbol, direction, volume, entry_price, actual_entry_price, current_price, unrealized_pnl, fee, market, mode, updated_at FROM positions")).fetchall()
            if not positions: 
                logger.debug("没有持仓数据需要同步")
                return
            
            position_updates, user_pnl, user_positions = [], {}, {}
            updated_count = 0
            now_dt = datetime.now()
            
            # 批量获取价格数据，减少重复查询
            symbols = set()
            for pos in positions:
                symbol = pos[2]  # symbol 是第三个字段
                symbol_code = symbol.split('.')[-1] if '.' in symbol else symbol
                symbols.add(symbol_code)
            
            # 批量获取价格
            symbol_prices = {}
            for symbol in symbols:
                price = self.get_price(symbol)
                if price:
                    symbol_prices[symbol] = price
            
            def _valid_price(v):
                try:
                    fv = float(v)
                    if fv == fv and fv > 0:
                        return fv
                except Exception:
                    pass
                return None

            for pos in positions:
                id, user_id, symbol, direction, volume, entry_price, actual_entry_price, current_price, unrealized_pnl, fee, market, mode, created_at = pos
                symbol_code = symbol.split('.')[-1] if '.' in symbol else symbol
                price = symbol_prices.get(symbol_code)
                
                if price:
                    from app.services.trading_rules import TradingRules
                    multiplier = TradingRules.get_multiplier(symbol_code)
                    new_unrealized_pnl = 0.0
                    price_f = _valid_price(price)
                    entry_f = _valid_price(entry_price)
                    actual_entry_f = _valid_price(actual_entry_price)
                    cost_f = actual_entry_f or entry_f
                    if price_f and cost_f:
                        if direction == "long" or direction == 1:
                            new_unrealized_pnl = (price_f - cost_f) * volume * multiplier
                        else:
                            new_unrealized_pnl = (cost_f - price_f) * volume * multiplier
                    
                    net_unrealized_pnl = new_unrealized_pnl - (fee or 0.0)
                    
                    # 每次都更新价格和盈亏，确保数据同步
                    user_pnl[user_id] = user_pnl.get(user_id, 0.0) + net_unrealized_pnl
                    # 使用字典格式，便于SQLAlchemy批量执行
                    position_updates.append({
                        "price": price, 
                        "unrealized_pnl": net_unrealized_pnl, 
                        "updated_at": now_dt,
                        "id": id
                    })
                    updated_count += 1
                    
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
                        "volume": volume, "entry_price": float(cost_f) if cost_f else (entry_price or 0.0), "actual_entry_price": float(actual_entry_f) if actual_entry_f else 0.0,
                        "current_price": price, "unrealized_pnl": net_unrealized_pnl if price else (unrealized_pnl or 0.0),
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
                    try:
                        volume = float(volume or 0.0)
                    except Exception:
                        volume = 0.0
                    if volume <= 0:
                        continue
                    if user_id not in user_positions: user_positions[user_id] = {}
                    user_positions[user_id][str(id)] = {
                        "symbol": symbol_code, "direction": direction if isinstance(direction, str) else ("long" if direction == 1 else "short"),
                        "volume": volume, "entry_price": entry_price, "actual_entry_price": actual_entry_price or 0.0, "current_price": current_price, "unrealized_pnl": unrealized_pnl,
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
                SET current_price = :price, unrealized_pnl = :unrealized_pnl, updated_at = :updated_at
                WHERE id = :id
                """)
                # 批量执行更新
                db.execute(update_query, position_updates)
            
            # 更新账户汇总 (数据库 + 缓存)
            for user_id, floating_pnl in user_pnl.items():
                account = db.query(Account).filter(Account.user_id == user_id).first()
                if account:
                    from app.config import settings
                    static_balance = account.static_balance or settings.default_initial_balance
                    
                    # 判断是实盘还是模拟盘
                    is_real = False
                    try:
                        from executor.future_executor import get_executor
                        executor = get_executor()
                        if executor and executor.connected:
                            is_real = not executor.is_sim  # 实盘时is_sim为False
                    except Exception:
                        pass
                    
                    # 计算总资产
                    # 注意：TQSDK的balance/static_balance字段不包含浮动盈亏
                    # 实盘：直接使用static_balance（期货公司计算好的），today_pnl由get_account_summary从TQSDK获取
                    # 模拟盘：总资产 = 静态余额 + 浮动盈亏
                    if is_real:
                        total_asset = static_balance  # 实盘直接使用static_balance
                        # 实盘时不更新today_pnl，由get_account_summary从TQSDK获取
                        account.total_asset = total_asset
                        account.updated_at = datetime.now()
                        # 缓存账户汇总（不包含today_pnl，由API层补充）
                        from app.core.cache_utils import set_cache
                        set_cache("account", {
                            "total_asset": total_asset, 
                            "static_balance": static_balance, 
                            "realized_pnl": 0.0, 
                            "floating_pnl": floating_pnl
                        }, user_id=user_id)
                    else:
                        total_asset = static_balance + floating_pnl  # 模拟盘使用计算值
                        realized_pnl = account.realized_pnl or 0.0
                        account.today_pnl = realized_pnl + floating_pnl
                        account.total_asset = total_asset
                        account.updated_at = datetime.now()
                        # 缓存账户汇总
                        from app.core.cache_utils import set_cache
                        set_cache("account", {
                            "total_asset": total_asset, 
                            "static_balance": static_balance, 
                            "today_pnl": account.today_pnl, 
                            "realized_pnl": realized_pnl, 
                            "floating_pnl": floating_pnl
                        }, user_id=user_id)
            
            # 批量更新持仓缓存 (Hash Set)
            for user_id, positions_data in user_positions.items():
                if positions_data:
                    # 先清除旧缓存，再设置新缓存
                    cache.delete(f"data:{user_id}:positions")
                    # 批量设置缓存
                    for pos_id, pos_data in positions_data.items():
                        cache.hset(f"data:{user_id}:positions", pos_id, pos_data)
                    cache.expire(f"data:{user_id}:positions", 86400)
                    logger.debug(f"更新Redis持仓缓存: user_id={user_id}, positions_count={len(positions_data)}")
            
            db.commit()
            sync_time = time.time() - start_time
            if updated_count > 0:
                logger.info(f"同步完成，更新 {updated_count} 个持仓价格，耗时 {sync_time:.2f} 秒")
            else:
                logger.debug(f"同步完成，无持仓价格更新，耗时 {sync_time:.2f} 秒")
        except Exception as e:
            logger.error(f"同步持仓失败: {e}")
            db.rollback()
        finally:
            db.close()
            
    def notify_price_change(self, symbol: str, price: float):
        """通知价格变化，触发同步
        
        Args:
            symbol: 品种代码
            price: 最新价格
        """
        try:
            # 立即同步数据库
            self._sync_positions_to_db_sync()
            # 发布价格更新事件
            cache.publish("price:updates", {
                "symbol": symbol,
                "price": price,
                "timestamp": time.time()
            })
            logger.debug(f"价格变化通知处理完成: {symbol} = {price}")
        except Exception as e:
            logger.error(f"处理价格变化通知失败: {e}")


            
    def _format_tqsdk_symbol(self, symbol: str) -> str:
        """格式化为 TQSDK 合约代码"""
        from app.services.trading_rules import TradingRules
        return TradingRules.format_tqsdk_symbol(symbol)
        
    def get_price(self, symbol: str) -> Optional[float]:
        """获取品种价格（同步方法，供其他模块调用）"""
        # 从 Redis 获取
        from app.core.cache_utils import get_cache
        price_data = get_cache("price", symbol=symbol)
        if price_data and "price" in price_data:
            return price_data["price"]
        return None
        
    async def notify_position_change(self):
        """通知持仓变化（由外部调用）"""
        # 清除缓存，强制重新查询
        from app.core.cache_utils import delete_cache
        delete_cache("has_positions")
        delete_cache("position_symbols")
        logger.debug("持仓变化通知已处理")


# 单例实例
_price_service_v2_instance: Optional[PriceServiceV2] = None


def get_price_service_v2() -> PriceServiceV2:
    """获取价格服务 V2 实例"""
    global _price_service_v2_instance
    if _price_service_v2_instance is None:
        _price_service_v2_instance = PriceServiceV2()
    return _price_service_v2_instance
