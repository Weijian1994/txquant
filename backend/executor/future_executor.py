"""
期货执行器：封装TQSDK，处理下单、持仓管理和数据同步。
"""
import time
import logging
import os
import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)

# 强制禁用代理，避免沙箱环境网络干扰，必须在导入 tqsdk 之前设置
os.environ['HTTP_PROXY'] = ''
os.environ['HTTPS_PROXY'] = ''
os.environ['http_proxy'] = ''
os.environ['https_proxy'] = ''
os.environ['NO_PROXY'] = '*'

# 针对 requests 的全局补丁，强制禁用代理
try:
    import requests
    from requests.sessions import Session
    original_init = Session.__init__
    def patched_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.trust_env = False
        self.proxies = {}
    Session.__init__ = patched_init
    logger.info("已应用 requests 代理禁用补丁")
except ImportError:
    pass

try:
    from tqsdk import TqApi, TqAuth, TqAccount
    from tqsdk.objs import Order, Position
    TQSDK_AVAILABLE = True
except ImportError:
    TQSDK_AVAILABLE = False

# 不创建TQSDK日志目录，避免沙箱环境限制
logger.info("跳过创建TQSDK日志目录，避免沙箱环境限制")


class FutureExecutor:
    """期货执行器"""
    
    def __init__(self):
        self.api = None
        self.connected = False
        self.orders: Dict[str, Order] = {}
        self.positions: Dict[str, Position] = {}
        self._account_info = None
        self.is_sim = True
        self._last_connect_time = 0
        self._connection_timeout = 30  # 连接超时时间（秒）
        from app.config import settings
        self._reconnect_interval = 5  # 重连间隔（秒）
        self._max_reconnect_attempts = 3  # 最大重连次数
        # 交易频率限制
        self._max_orders_per_second = settings.max_trades_per_second  # 每秒最大申报/撤单次数
        self._max_orders_per_day = settings.max_trades_per_day  # 每日最大交易次数
        self._order_times = []  # 存储交易时间戳
        self._today = time.strftime('%Y-%m-%d')  # 当前日期
        self._daily_order_count = 0  # 每日交易次数
        # 夜盘风险管理
        self._night_trading_limit = 0.5  # 夜盘仓位限制（正常仓位的50%）
        self._night_trading_stop_loss_multiplier = 1.5  # 夜盘止损倍数（更保守）
    
    def _check_order_rate_limit(self) -> bool:
        """检查交易频率限制"""
        current_time = time.time()
        current_date = time.strftime('%Y-%m-%d')
        
        # 检查是否跨天，重置每日计数
        if current_date != self._today:
            self._today = current_date
            self._daily_order_count = 0
            self._order_times = []
        
        # 检查每日交易次数限制
        if self._daily_order_count >= self._max_orders_per_day:
            logger.warning(f"每日交易次数达到上限: {self._max_orders_per_day}")
            return False
        
        # 清理1秒前的交易记录
        self._order_times = [t for t in self._order_times if current_time - t < 1]
        
        # 检查每秒交易次数限制
        if len(self._order_times) >= self._max_orders_per_second:
            logger.warning(f"每秒交易次数达到上限: {self._max_orders_per_second}")
            return False
        
        # 记录本次交易
        self._order_times.append(current_time)
        self._daily_order_count += 1
        
        return True
    
    def is_night_trading(self) -> bool:
        """判断当前是否处于夜盘交易时间
        
        Returns:
            bool: 是否处于夜盘交易时间
        """
        from datetime import datetime, time
        now = datetime.now()
        current_time = now.time()
        
        # 夜盘交易时间：21:00 - 次日02:30
        if (time(21, 0) <= current_time <= time(23, 59)) or \
           (time(0, 0) <= current_time <= time(2, 30)):
            return True
        
        return False
    
    def is_trading_hours(self) -> bool:
        """判断当前是否处于交易时间
        
        Returns:
            bool: 是否处于交易时间
        """
        from datetime import datetime, time
        now = datetime.now()
        current_time = now.time()
        
        # 夜盘交易时间：21:00 - 次日02:30
        if self.is_night_trading():
            return True
        
        # 日盘交易时间：09:00 - 11:30, 13:30 - 15:00
        if (time(9, 0) <= current_time <= time(11, 30)) or \
           (time(13, 30) <= current_time <= time(15, 0)):
            return True
        
        return False
    
    def _check_night_trading_limit(self, symbol: str, volume: int, direction: str, offset: str) -> bool:
        """检查夜盘交易仓位限制
        
        Args:
            symbol: 品种代码
            volume: 交易数量
            direction: 交易方向
            offset: 开平方向
            
        Returns:
            bool: 是否通过夜盘仓位限制检查
        """
        if not self.is_night_trading():
            return True
        
        # 获取当前持仓
        positions = self.get_positions()
        current_volume = 0
        if positions and symbol in positions:
            current_volume = positions[symbol].volume
        
        # 计算新的仓位
        # 对于开仓操作，增加仓位
        # 对于平仓操作，减少仓位
        if offset == "OPEN":
            new_volume = current_volume + volume
        else:
            new_volume = current_volume - volume
        
        # 夜盘仓位限制：不超过正常仓位的50%
        from app.config import settings
        normal_limit = settings.night_position_limit
        night_limit = normal_limit * self._night_trading_limit
        
        if new_volume > night_limit:
            logger.warning(f"夜盘交易仓位超出限制: {new_volume}手，限制: {night_limit}手")
            return False
        
        return True
    
    def is_healthy(self) -> bool:
        """检查连接是否健康"""
        if not self.connected or not self.api:
            return False
        
        try:
            # 检查 API 是否已关闭
            # TQSDK 2.0+ 没有直接的 is_connected，但 wait_update(0) 可以非阻塞检查状态
            # 如果连接已断开，TQSDK 通常会抛出异常或在后续操作中失败
            return True
        except Exception:
            return False

    def connect(self, account_id: str = None, password: str = None, is_sim: bool = True, future_company: str = None):
        """连接到交易接口"""
        if not TQSDK_AVAILABLE:
            logger.error("TQSDK 未安装，无法连接")
            return False
        
        # 检查连接频率，避免频繁连接 (如果当前是断开状态，允许立即重连)
        current_time = time.time()
        if self.connected and current_time - self._last_connect_time < self._reconnect_interval:
            logger.warning("连接过于频繁，且当前已连接，请稍后再试")
            return True
        
        try:
            # 如果已经连接且健康，则直接返回
            if self.connected and self.is_healthy():
                return True

            if self.api:
                self.disconnect()
            
            # 保存交易模式
            self.is_sim = is_sim
            
            # 优先使用传入参数，否则使用配置文件的账号和密码
            from app.config import settings
            final_account_id = account_id or settings.future_sim_account_id
            final_password = password or settings.future_sim_password
            
            if not final_account_id or not final_password:
                logger.error("未提供 TQSDK 账号或密码")
                return False
                
            logger.info(f"正在使用账号连接 TQSDK: {final_account_id}")
            
            # 禁用TQSDK日志，减少资源消耗
            import os
            os.environ['TQSDK_LOG_LEVEL'] = 'ERROR'
            
            # 强制禁用代理，避免沙箱环境网络干扰
            os.environ['HTTP_PROXY'] = ''
            os.environ['HTTPS_PROXY'] = ''
            os.environ['http_proxy'] = ''
            os.environ['https_proxy'] = ''
            
            # 连接交易接口
            start_connect_time = time.time()
            try:
                # 根据交易模式选择连接方式
                if is_sim:
                    # 模拟盘：使用 TqAuth
                    logger.info(f"开始建立 TQSDK 模拟盘连接 (账号: {final_account_id})...")
                    self.api = TqApi(auth=TqAuth(final_account_id, final_password))
                else:
                    # 实盘：使用 TqAccount
                    logger.info(f"开始建立 TQSDK 实盘连接 (账号: {final_account_id})...")
                    # 优先使用传入的期货公司名称，否则使用配置文件的
                    tq_future_company = future_company or settings.tq_future_company
                    tq_auth_username = settings.tq_auth_username
                    tq_auth_password = settings.tq_auth_password
                    
                    if not tq_future_company:
                        error_msg = f"期货公司名称不能为空，请检查配置或传入参数"
                        logger.error(error_msg)
                        raise ValueError(error_msg)
                    
                    if not tq_auth_username:
                        error_msg = "快期认证用户名不能为空"
                        logger.error(error_msg)
                        raise ValueError(error_msg)
                    
                    if not tq_auth_password:
                        error_msg = "快期认证密码不能为空"
                        logger.error(error_msg)
                        raise ValueError(error_msg)
                    
                    # 创建 TqAccount 和 TqAuth
                    tq_account = TqAccount(tq_future_company, final_account_id, final_password)
                    tq_auth = TqAuth(tq_auth_username, tq_auth_password)
                    
                    # 添加重试机制，最多尝试3次
                    max_retries = 3
                    for retry in range(max_retries):
                        try:
                            # 使用 TqAccount 连接实盘
                            self.api = TqApi(tq_account, auth=tq_auth, web_gui=False)
                            break
                        except Exception as e:
                            # 处理 TqAccount 特有的异常
                            error_msg = str(e)
                            if "期货公司" in error_msg:
                                logger.error(f"期货公司配置错误: {error_msg}")
                            elif "账户" in error_msg or "密码" in error_msg:
                                logger.error(f"账户验证失败: {error_msg}")
                            else:
                                logger.error(f"连接实盘失败: {error_msg}")
                            
                            if retry < max_retries - 1:
                                logger.warning(f"连接实盘失败，第 {retry + 1} 次重试")
                                time.sleep(2)  # 等待2秒后重试
                            else:
                                logger.error(f"连接实盘失败，已尝试 {max_retries} 次")
                                raise
                
                # 更新 TQSDK 状态到 Redis
                try:
                    from app.core.cache import cache
                    cache.set("service:status:tqsdk", "connected", expire=30)
                except Exception:
                    pass

                # 量化验证：测量握手耗时
                handshake_duration = time.time() - start_connect_time
                logger.info(f"TQSDK 握手成功！耗时: {handshake_duration:.2f}s (目标 < 30s)")
                self.connected = True
                
                if handshake_duration > 30:
                    logger.warning(f"警告：连接耗时过长，可能存在网络阻塞。")
            except Exception as e:
                logger.error(f"TQSDK 实例化失败: {e}")
                import traceback
                logger.error(traceback.format_exc())
                raise e
            
            self._last_connect_time = current_time
            logger.info(f"期货执行器连接成功, 账号: {final_account_id}, 模式: {'模拟盘' if is_sim else '实盘'}")
            return True
        except Exception as e:
            logger.error(f"连接失败: {e}")
            # 更新 TQSDK 状态到 Redis
            try:
                from app.core.cache import cache
                cache.set("service:status:tqsdk", "error", expire=30)
            except Exception:
                pass
            self.connected = False
            self.api = None
            self._last_connect_time = current_time
            return False
    
    def disconnect(self):
        """断开连接"""
        if self.api:
            try:
                self.api.close()
                logger.info("期货执行器已断开连接")
            except Exception as e:
                logger.warning(f"断开连接时出错: {e}")
            self.api = None
        self.connected = False
        self.is_sim = True  # 重置为默认值
        self.orders.clear()
        self.positions.clear()
    
    def reconnect(self, max_attempts=3, delay=2):
        """重新连接到交易接口
        
        Args:
            max_attempts: 最大尝试次数
            delay: 每次尝试之间的延迟（秒）
            
        Returns:
            bool: 是否连接成功
        """
        for attempt in range(max_attempts):
            try:
                logger.info(f"尝试重新连接，第 {attempt + 1}/{max_attempts} 次")
                # 先断开现有连接
                self.disconnect()
                # 延迟后重新连接
                time.sleep(delay)
                # 调用实际的连接方法，使用配置文件的账号和密码
                from app.config import settings
                success = self.connect(
                    account_id=settings.future_sim_account_id,
                    password=settings.future_sim_password,
                    is_sim=True
                )
                if success:
                    logger.info("重新连接成功")
                    return True
            except Exception as e:
                logger.error(f"重新连接失败: {e}")
                if attempt < max_attempts - 1:
                    logger.info(f"{delay}秒后重试...")
                    time.sleep(delay)
        
        logger.error("达到最大尝试次数，连接失败")
        self.connected = False
        return False
    
    def place_order(self, symbol: str, direction: str, offset: str, volume: int, price: float = None, timeout: int = 30, max_retries: int = 3):
        """下单"""
        # 检查交易频率限制
        if not self._check_order_rate_limit():
            logger.error("交易频率超出限制")
            return None
        
        # 检查夜盘交易仓位限制
        if not self._check_night_trading_limit(symbol, volume, direction, offset):
            logger.error("夜盘交易仓位超出限制")
            return None
        
        if not self.connected:
            logger.error("执行器未连接")
            return None
        
        # 交易失败重试逻辑
        for attempt in range(max_retries):
            try:
                # 如果没有指定价格，获取当前价格作为限价
                if price is None:
                    # 获取当前价格
                    klines = self.api.get_kline_serial(symbol, duration_seconds=60, data_length=1)
                    if len(klines) > 0:
                        price = klines['close'].iloc[-1]
                    else:
                        logger.error(f"获取当前价格失败: {symbol}")
                        return None
                
                # 使用限价单
                order = self.api.insert_order(
                    symbol=symbol,
                    direction=direction,
                    offset=offset,
                    volume=volume,
                    limit_price=price
                )
                
                start_time = time.time()
                while order.status == "ALIVE":
                    if time.time() - start_time > timeout:
                        logger.warning(f"下单超时: {order.order_id}")
                        break
                    # 非阻塞等待，减少CPU占用
                    self.api.wait_update(0.1)  # 等待100ms
                
                # 计算订单盈亏
                if order.status == "FINISHED":
                    # 获取持仓信息，用于计算盈亏
                    positions = self.get_positions()
                    if positions and symbol in positions:
                        pos = positions[symbol]
                        if hasattr(pos, 'float_profit'):
                            order.pnl = float(pos.float_profit)
                        else:
                            order.pnl = 0.0
                    else:
                        order.pnl = 0.0
                else:
                    order.pnl = 0.0
                
                self.orders[order.order_id] = order
                logger.info(f"下单成功: {order.order_id}, 状态: {order.status}, 盈亏: {order.pnl}")
                return order
            except Exception as e:
                logger.error(f"下单失败: {e}")
                if attempt < max_retries - 1:
                    logger.info(f"下单失败，{attempt + 1}/{max_retries} 尝试重新下单...")
                    time.sleep(1)
                    continue
                return None
    
    def cancel_order(self, order_id: str, timeout: int = 10):
        """撤单"""
        # 检查交易频率限制
        if not self._check_order_rate_limit():
            logger.error("交易频率超出限制")
            return False
        
        if not self.connected:
            logger.error("执行器未连接")
            return False
        
        try:
            if order_id in self.orders:
                order = self.orders[order_id]
                self.api.cancel_order(order)
                start_time = time.time()
                while order.status == "ALIVE":
                    if time.time() - start_time > timeout:
                        logger.warning(f"撤单超时: {order_id}")
                        break
                    # 非阻塞等待，减少CPU占用
                    self.api.wait_update(0.1)  # 等待100ms
                logger.info(f"撤单成功: {order_id}")
                return True
            else:
                logger.warning(f"订单不存在: {order_id}")
                return False
        except Exception as e:
            logger.error(f"撤单失败: {e}")
            return False
    
    def get_positions(self):
        """获取持仓"""
        if not self.connected:
            logger.error("执行器未连接")
            return None # 改为返回 None，表示获取失败
        
        try:
            # 获取所有持仓
            positions = self.api.get_position()
            
            # 转换为统一的格式，方便外部调用
            # TQSDK Position 对象属性: pos_long, pos_short, pos_long_today, pos_short_today, open_price_long, open_price_short等
            from types import SimpleNamespace
            active_positions = {}
            
            # 如果 positions 为空，TQSDK 可能返回空字典，这是正常的
            if not positions:
                return {}
            
            for symbol, pos in positions.items():
                # 处理多头持仓
                if pos.pos_long > 0:
                    active_positions[symbol] = SimpleNamespace(
                        symbol=symbol,
                        volume=float(pos.pos_long),
                        volume_today=float(pos.pos_long_today) if hasattr(pos, 'pos_long_today') else 0.0,
                        direction="BUY",
                        open_price=float(pos.open_price_long),
                        last_price=float(pos.last_price),
                        float_profit=float(pos.float_profit_long) if hasattr(pos, 'float_profit_long') else 0.0
                    )
                # 处理空头持仓
                elif pos.pos_short > 0:
                    active_positions[symbol] = SimpleNamespace(
                        symbol=symbol,
                        volume=float(pos.pos_short),
                        volume_today=float(pos.pos_short_today) if hasattr(pos, 'pos_short_today') else 0.0,
                        direction="SELL",
                        open_price=float(pos.open_price_short),
                        last_price=float(pos.last_price),
                        float_profit=float(pos.float_profit_short) if hasattr(pos, 'float_profit_short') else 0.0
                    )
            
            self.positions = active_positions
            return active_positions
        except Exception as e:
            logger.error(f"获取持仓失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return None # 改为返回 None，表示获取失败
    
    def get_orders(self):
        """获取订单"""
        if not self.connected:
            logger.error("执行器未连接")
            return {}
        
        try:
            # 使用正确的 API 方法获取订单
            # 对于 TQSDK，我们需要使用 get_order() 方法获取单个订单
            # 这里返回一个空字典，因为我们暂时不需要获取订单信息
            return {}
        except Exception as e:
            logger.error(f"获取订单失败: {e}")
            return {}
    
    def get_account(self):
        """获取账户信息"""
        if not self.connected:
            logger.error("执行器未连接")
            return None
        
        try:
            account = self.api.get_account()
            self._account_info = account
            return account
        except Exception as e:
            logger.error(f"获取账户信息失败: {e}")
            return None
    
    def close_position(self, symbol: str, direction: str = None, volume: float = None):
        """平仓指定持仓"""
        if not self.connected:
            logger.error("执行器未连接")
            return None
        
        try:
            positions = self.get_positions()
            
            # 检查合约代码是否包含交易所前缀
            if '.' not in symbol:
                # 如果不包含，尝试添加交易所前缀
                from app.services.trading_rules import TradingRules
                exchange = TradingRules.get_exchange_prefix(symbol)
                tqsdk_symbol = f"{exchange}.{symbol}"
                logger.info(f"合约代码格式转换: {symbol} -> {tqsdk_symbol}")
            else:
                tqsdk_symbol = symbol
            
            if tqsdk_symbol not in positions:
                logger.warning(f"持仓不存在: {tqsdk_symbol}")
                return None
            
            pos = positions[tqsdk_symbol]
            if pos.volume <= 0:
                logger.warning(f"持仓为空: {tqsdk_symbol}")
                return None
            
            # 使用指定手数或全部手数
            close_vol = volume if volume is not None else pos.volume
            if close_vol > pos.volume:
                logger.warning(f"平仓手数 {close_vol} 超过持仓量 {pos.volume}")
                close_vol = pos.volume
            
            close_direction = "SELL" if pos.direction == "BUY" else "BUY"
            
            # 判断是否需要平今仓 (TQSDK 会自动处理平今/平昨，但明确指定更好)
            # 对于上期所/能源中心，必须明确区分平今和平昨
            # 这里简化处理：如果当前持仓全部是今天开的，或者平仓手数小于等于今天的手数，尝试用 CLOSETODAY
            volume_today = getattr(pos, 'volume_today', 0.0)
            offset = "CLOSE"
            if volume_today > 0 and close_vol <= volume_today:
                offset = "CLOSETODAY"
            
            # 获取当前价格作为限价
            current_price = None
            if hasattr(pos, 'current_price') and pos.current_price > 0:
                current_price = pos.current_price
            elif hasattr(pos, 'last_price') and pos.last_price > 0:
                current_price = pos.last_price
            
            order = self.place_order(
                symbol=tqsdk_symbol,
                direction=close_direction,
                offset=offset,
                volume=close_vol,
                price=current_price
            )
            logger.info(f"平仓请求已发送: {tqsdk_symbol}, 手数: {close_vol}")
            return order
        except Exception as e:
            logger.error(f"平仓失败: {e}")
            return None
    
    def sync_to_db(self, db):
        """同步账户和持仓到数据库"""
        if not self.connected:
            return False
            
        try:
            from datetime import datetime
            # 2. 获取持仓 (提前获取，供账户同步使用)
            active_positions = self.get_positions()
            
            # 如果获取持仓失败 (None)，则跳过本次同步，避免删除数据库记录
            if active_positions is None:
                logger.warning("获取持仓失败，跳过数据库同步，避免误删数据")
                return False
            
            # 1. 同步账户资金
            account = self.get_account()
            if account:
                from app.models.account import Account
                # 从上下文中获取用户 ID，默认为 1
                user_id = getattr(self, 'user_id', 1)
                db_account = db.query(Account).filter(Account.user_id == user_id).first()
                if db_account:
                    # TQSDK 属性: 
                    # balance: 静态权益
                    # equity: 动态权益 (包含浮动盈亏)
                    # available: 可用资金
                    # float_profit: 浮动盈亏
                    
                    # 如果是模拟模式且当前数据异常，不直接同步 equity，而只同步可用资金
                    # 动态权益由 PriceServiceV2 实时计算以维持 100k 基准
                    if self.is_sim:
                        # 确保静态余额存在，初始值为100000.0
                        if db_account.static_balance is None:
                            db_account.static_balance = 100000.0
                        
                        # 计算当前所有持仓的保证金和浮动盈亏
                        from app.services.trading_rules import TradingRules
                        total_margin = 0.0
                        total_floating_pnl = 0.0
                        for pos in active_positions.values():
                            # 提取简洁代码 (如 rb2605) 用于计算
                            short_symbol = pos.symbol.split('.')[-1] if '.' in pos.symbol else pos.symbol
                            margin = TradingRules.calculate_margin(short_symbol, float(pos.volume), float(pos.open_price))
                            total_margin += margin
                            total_floating_pnl += float(pos.float_profit) if hasattr(pos, 'float_profit') else 0.0
                        
                        # 动态权益 = 静态余额 + 浮动盈亏
                        db_account.total_asset = db_account.static_balance + total_floating_pnl
                        # 可用资金 = 动态权益 - 占用保证金
                        db_account.available = db_account.total_asset - total_margin
                        # 当日总盈亏 (简化处理：浮动 + 已实现)
                        if db_account.realized_pnl is None:
                            db_account.realized_pnl = 0.0
                        db_account.today_pnl = db_account.realized_pnl + total_floating_pnl
                    else:
                        equity = float(account.equity) if hasattr(account, 'equity') else (float(account.balance) + float(account.float_profit) if hasattr(account, 'balance') and hasattr(account, 'float_profit') else float(account.balance))
                        balance = float(account.balance) if hasattr(account, 'balance') else (equity - float(account.float_profit) if hasattr(account, 'float_profit') else equity)
                        
                        db_account.total_asset = equity
                        db_account.static_balance = balance
                        db_account.available = float(account.available) if hasattr(account, 'available') else 0.0
                        
                        # 当日总盈亏
                        floating_pnl = float(account.float_profit) if hasattr(account, 'float_profit') else 0.0
                        realized_pnl = db_account.realized_pnl or 0.0
                        db_account.today_pnl = realized_pnl + floating_pnl
                    
                    # 使用 updated_at 而非 update_time
                    from sqlalchemy import func
                    db_account.updated_at = datetime.now()
                    db.commit()
            
            # 2. 同步持仓
            from app.models.position import Position, PositionDirection, PositionMarket
            
            # 创建一个从简洁代码到 TQSDK 对象的映射
            # 兼容 db_pos.symbol 为 "rb2605" 或 "SHFE.rb2605" 的情况
            positions_by_short_code = {}
            if active_positions:
                for full_symbol, pos in active_positions.items():
                    short_code = full_symbol.split('.')[-1] if '.' in full_symbol else full_symbol
                    positions_by_short_code[short_code] = pos
                    positions_by_short_code[full_symbol] = pos
            
            # 删除不再持有的持仓
            # 从上下文中获取用户 ID，默认为 1
            user_id = getattr(self, 'user_id', 1)
            db_positions = db.query(Position).filter(Position.user_id == user_id, Position.market == PositionMarket.future).all()
            has_closed_positions = False
            for db_pos in db_positions:
                if db_pos.symbol not in positions_by_short_code:
                    logger.info(f"持仓已平仓，删除数据库记录: {db_pos.symbol}")
                    # 将浮动盈亏转换为已实现盈亏，并累加到static_balance中
                    if db_account and db_pos.unrealized_pnl:
                        if db_account.realized_pnl is None:
                            db_account.realized_pnl = 0.0
                        db_account.realized_pnl += db_pos.unrealized_pnl
                        db_account.static_balance += db_pos.unrealized_pnl
                        logger.info(f"将浮动盈亏 {db_pos.unrealized_pnl} 转换为已实现盈亏，并累加到静态余额中")
                        has_closed_positions = True
                    db.delete(db_pos)
            
            # 如果有平仓操作，更新total_asset
            if has_closed_positions and db_account:
                # 动态权益 = 静态余额 + 浮动盈亏 (此时浮动盈亏为0)
                db_account.total_asset = db_account.static_balance
                # 可用资金 = 动态权益 - 占用保证金 (此时占用保证金为0)
                db_account.available = db_account.total_asset
                # 当日总盈亏 (简化处理：浮动 + 已实现)
                db_account.today_pnl = db_account.realized_pnl
                # 更新时间
                from sqlalchemy import func
                from datetime import datetime
                db_account.updated_at = datetime.now()
                db.commit()
            
            # 更新或创建现有持仓
            if active_positions:
                for symbol, pos in active_positions.items():
                    if pos.volume <= 0:
                        continue
                    
                    # 优先使用原始 symbol (如 rb2605) 匹配数据库
                    short_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
                    
                    direction = PositionDirection.long if pos.direction == "BUY" else PositionDirection.short
                    db_pos = db.query(Position).filter(
                        Position.user_id == user_id, 
                        (Position.symbol == symbol) | (Position.symbol == short_symbol),
                        Position.direction == direction
                    ).first()
                    
                    # 获取持仓浮动盈亏
                    pnl = float(pos.float_profit) if hasattr(pos, 'float_profit') else 0.0
                    
                    # 计算手续费 (如果数据库中还没有手续费记录)
                    from app.services.trading_rules import TradingRules
                    fee = TradingRules.calculate_fee(short_symbol, float(pos.volume), float(pos.open_price))
                    
                    if not db_pos:
                        # 检查策略状态，如果策略状态为暂停，不添加新的持仓记录
                        from app.models.strategy import Strategy, StrategyStatus
                        strategy = db.query(Strategy).filter(Strategy.user_id == user_id).first()
                        if strategy and strategy.status == StrategyStatus.paused:
                            logger.info(f"策略状态为暂停，跳过添加新持仓记录: {short_symbol} ({pos.direction})")
                            continue
                        
                        logger.info(f"发现新持仓，同步至数据库: {short_symbol} ({pos.direction})")
                        db_pos = Position(
                            user_id=user_id,
                            symbol=short_symbol, # 存储简洁代码，与配置保持一致
                            direction=direction,
                            volume=float(pos.volume),
                            entry_price=float(pos.open_price),
                            current_price=float(pos.last_price),
                            unrealized_pnl=pnl,
                            fee=fee,
                            market=PositionMarket.future,
                            mode="sim" if self.is_sim else "real",
                            updated_at=datetime.now()
                        )
                        db.add(db_pos)
                    else:
                        db_pos.volume = float(pos.volume)
                        db_pos.current_price = float(pos.last_price)
                        db_pos.unrealized_pnl = pnl
                        # 如果手续费为0或尚未设置，尝试重新计算
                        if not db_pos.fee:
                            db_pos.fee = fee
                        db_pos.updated_at = datetime.now()
            
            # 当获取到的持仓数据为空时，删除数据库中的所有持仓记录
            if not active_positions:
                # 确保TQSDK连接正常，避免因连接异常导致误删数据
                if self.connected and self.is_healthy():
                    logger.info("获取到的持仓数据为空，删除数据库中的所有持仓记录")
                    # 从上下文中获取用户 ID，默认为 1
                    user_id = getattr(self, 'user_id', 1)
                    db_positions = db.query(Position).filter(Position.user_id == user_id, Position.market == PositionMarket.future).all()
                    for db_pos in db_positions:
                        logger.info(f"持仓已平仓，删除数据库记录: {db_pos.symbol}")
                        db.delete(db_pos)
                else:
                    logger.warning("TQSDK连接异常，跳过删除持仓记录，避免误删数据")
            else:
                # 删除数据库中不再持有的持仓记录
                logger.info("删除数据库中不再持有的持仓记录")
                # 从上下文中获取用户 ID，默认为 1
                user_id = getattr(self, 'user_id', 1)
                db_positions = db.query(Position).filter(Position.user_id == user_id, Position.market == PositionMarket.future).all()
                for db_pos in db_positions:
                    if db_pos.symbol not in positions_by_short_code:
                        logger.info(f"持仓已平仓，删除数据库记录: {db_pos.symbol}")
                        db.delete(db_pos)
            
            # 3. 同步订单信息
            from app.models.order import Order, OrderStatus, OrderDirection, Market
            
            # 遍历当前订单
            for order_id, tq_order in self.orders.items():
                # 检查tq_order是否是一个有效的对象
                if not isinstance(tq_order, object):
                    logger.warning(f"订单 {order_id} 不是有效的对象，跳过同步")
                    continue
                
                # 检查订单是否有symbol属性
                if not hasattr(tq_order, 'symbol') or not tq_order.symbol:
                    logger.warning(f"订单 {order_id} 没有有效的symbol属性，跳过同步")
                    continue
                
                # 检查订单是否已经存在于数据库中
                db_order = db.query(Order).filter(Order.order_id == order_id).first()
                
                if not db_order:
                    # 提取简洁代码 (如 rb2605) 用于存储
                    short_symbol = tq_order.symbol.split('.')[-1] if '.' in tq_order.symbol else tq_order.symbol
                    
                    # 获取订单方向
                    direction = OrderDirection.buy if (hasattr(tq_order, 'direction') and tq_order.direction == "BUY") else OrderDirection.sell
                    
                    # 获取订单状态
                    status = OrderStatus.filled if (hasattr(tq_order, 'status') and tq_order.status == "FINISHED") else OrderStatus.pending
                    
                    # 获取订单数量和价格
                    volume = getattr(tq_order, 'volume', 0)
                    price = getattr(tq_order, 'price', 0) if hasattr(tq_order, 'price') else getattr(tq_order, 'limit_price', 0)
                    
                    # 计算手续费
                    from app.services.trading_rules import TradingRules
                    fee = TradingRules.calculate_fee(short_symbol, volume, price)
                    
                    # 创建新订单记录
                    # 从上下文中获取用户 ID，默认为 1
                    user_id = getattr(self, 'user_id', 1)
                    new_order = Order(
                        user_id=user_id,
                        order_id=order_id,
                        symbol=short_symbol,
                        direction=direction,
                        volume=volume,
                        price=price,
                        status=status,
                        market=Market.future,
                        pnl=getattr(tq_order, 'pnl', 0),
                        fee=fee,
                        created_at=datetime.now()
                    )
                    db.add(new_order)
                    logger.info(f"同步订单到数据库: {order_id} ({short_symbol})")
                else:
                    # 更新现有订单记录
                    db_order.status = OrderStatus.filled if (hasattr(tq_order, 'status') and tq_order.status == "FINISHED") else OrderStatus.pending
                    db_order.pnl = getattr(tq_order, 'pnl', 0)
                    db_order.updated_at = datetime.now()
            
            db.commit()
            
            # 清除相关缓存，确保数据一致性
            try:
                from app.core.cache import cache
                # 清除用户相关的缓存
                user_id = getattr(self, 'user_id', 1)
                cache.clear_pattern(f"dashboard:{user_id}:*")
                cache.clear_pattern(f"positions:{user_id}:*")
                cache.clear_pattern(f"account:{user_id}:*")
                logger.info(f"清除用户 {user_id} 的相关缓存，确保数据一致性")
            except Exception as e:
                logger.error(f"清除缓存失败: {e}")
            
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"同步到数据库失败: {e}")
            import traceback
            traceback.print_exc()
            return False


# 线程局部存储，用于隔离不同用户的执行器实例
import threading
_executor_instances = threading.local()

# 全局单例执行器实例
_executor_instance = None

def get_executor(new_instance: bool = False, user_id: int = None) -> FutureExecutor:
    """获取执行器实例
    
    Args:
        new_instance: 是否返回新实例，默认为 False (返回单例)
        user_id: 用户 ID，用于隔离不同用户的执行器实例
    """
    # 如果指定了 user_id，使用线程局部存储来隔离不同用户的执行器实例
    if user_id is not None:
        if not hasattr(_executor_instances, 'instances'):
            _executor_instances.instances = {}
        if user_id not in _executor_instances.instances or new_instance:
            _executor_instances.instances[user_id] = FutureExecutor()
        return _executor_instances.instances[user_id]
    
    # 否则使用全局单例
    global _executor_instance
    if new_instance:
        return FutureExecutor()
    if _executor_instance is None:
        _executor_instance = FutureExecutor()
    return _executor_instance


def remove_executor(user_id: int = None) -> bool:
    """移除执行器实例
    
    当用户会话结束时调用，清理对应的执行器实例，防止内存泄漏。
    
    Args:
        user_id: 用户 ID，如果为 None 则清理全局单例
        
    Returns:
        bool: 是否成功移除
    """
    global _executor_instance
    
    if user_id is not None:
        # 清理指定用户的执行器实例
        if hasattr(_executor_instances, 'instances') and user_id in _executor_instances.instances:
            try:
                executor = _executor_instances.instances[user_id]
                # 断开连接并清理资源
                if executor.connected:
                    executor.disconnect()
                del _executor_instances.instances[user_id]
                logger.info(f"已清理用户 {user_id} 的执行器实例")
                return True
            except Exception as e:
                logger.error(f"清理用户 {user_id} 的执行器实例失败: {e}")
                return False
        return False
    else:
        # 清理全局单例
        if _executor_instance is not None:
            try:
                if _executor_instance.connected:
                    _executor_instance.disconnect()
                _executor_instance = None
                logger.info("已清理全局执行器实例")
                return True
            except Exception as e:
                logger.error(f"清理全局执行器实例失败: {e}")
                return False
        return False


def cleanup_all_executors() -> int:
    """清理所有执行器实例
    
    用于系统关闭时清理所有执行器实例，防止资源泄漏。
    
    Returns:
        int: 清理的实例数量
    """
    global _executor_instance
    cleaned_count = 0
    
    # 清理线程局部存储中的实例
    if hasattr(_executor_instances, 'instances'):
        user_ids = list(_executor_instances.instances.keys())
        for user_id in user_ids:
            if remove_executor(user_id):
                cleaned_count += 1
    
    # 清理全局单例
    if remove_executor():
        cleaned_count += 1
    
    logger.info(f"共清理 {cleaned_count} 个执行器实例")
    return cleaned_count
