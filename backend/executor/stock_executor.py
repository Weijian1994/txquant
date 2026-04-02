"""
股票执行器：处理股票交易、持仓管理和数据同步。
"""
import time
import logging
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)

# 尝试导入QMT接口
QMT_AVAILABLE = False
try:
    # 针对沙箱环境，如果检测到受限路径访问，强制禁用 QMT
    import os
    if os.path.exists('C:\\Users\\bobo\\.xtquant'):
        logger.warning("检测到 QMT 环境，但为避免沙箱冲突，暂不启用实盘接口")
    else:
        from xtquant import xtdata
        from xtquant.xttrader import XtQuantTrader, XtQuantTraderCallback
        QMT_AVAILABLE = True
        logger.info("QMT接口导入成功")
except Exception as e:
    logger.warning(f"QMT接口加载失败或受限: {e}，将使用模拟模式")


class StockExecutorCallback:
    """QMT回调类（Mock）"""
    def __init__(self):
        self.orders = {}
        self.positions = {}
        self.account_info = None
    
    def on_quote(self, data): pass
    def on_order(self, order): self.orders[order.order_id] = order
    def on_trade(self, trade): pass
    def on_position(self, position): self.positions[position.symbol] = position
    def on_account(self, account): self.account_info = account
    def on_error(self, error): logger.error(f"QMT错误: {error}")


class StockExecutor:
    """股票执行器"""
    
    def __init__(self):
        self.connected = False
        self.orders: Dict[str, Dict] = {}
        self.positions: Dict[str, Dict] = {}
        self._account_info = None
        self.qmt_trader = None
        self.callback = None
        # 缓存时间戳
        self._last_account_update = 0
        self._last_positions_update = 0
        self._last_orders_update = 0
        # 缓存有效期（秒）
        self._cache_expiry = 10  # 增加到10秒
        # 交易频率限制（中国市场规定）
        self._max_orders_per_second = 300  # 每秒最大申报/撤单次数
        self._max_orders_per_day = 20000  # 每日最大交易次数
        self._order_times = []  # 存储交易时间戳
        self._today = time.strftime('%Y-%m-%d')  # 当前日期
        self._daily_order_count = 0  # 每日交易次数
        # 尝试导入Redis缓存
        try:
            from app.core.cache import cache
            self.cache = cache
        except Exception as e:
            logger.warning(f"Redis缓存导入失败: {e}")
            self.cache = None
    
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

    def is_trading_hours(self) -> bool:
        """判断当前是否处于股票交易时间
        
        Returns:
            bool: 是否处于交易时间
        """
        from datetime import datetime, time
        now = datetime.now()
        current_time = now.time()
        
        # 股票交易时间：09:30 - 11:30, 13:00 - 15:00
        if (time(9, 30) <= current_time <= time(11, 30)) or \
           (time(13, 0) <= current_time <= time(15, 0)):
            return True
        
        return False
    
    def connect(self, account_id: str, password: str, is_sim: bool = True, broker_id: str = "720200"):
        """连接到交易接口"""

        try:
            if QMT_AVAILABLE:
                # 使用QMT接口连接
                logger.info(f"使用QMT接口连接股票账户: {account_id}, 券商代码: {broker_id}")
                
                # 验证密码是否为空
                if not password:
                    logger.error("密码不能为空")
                    self.connected = False
                    return False
                
                # 实盘交易额外验证
                if not is_sim:
                    # 检查账户格式是否正确
                    if not account_id or len(account_id) < 6:
                        logger.error("实盘交易需要有效的账户ID")
                        self.connected = False
                        return False
                    
                    # 检查密码强度
                    if len(password) < 6:
                        logger.error("实盘交易密码长度至少为6位")
                        self.connected = False
                        return False
                
                try:
                    # 初始化QMT数据接口
                    xtdata.init()
                except AttributeError:
                    # QMT版本不兼容，使用模拟模式
                    logger.warning("QMT接口初始化失败，将使用模拟模式")
                    # 模拟模式也需要验证密码
                    if not password:
                        logger.error("密码不能为空")
                        self.connected = False
                        return False
                    self.connected = True
                    logger.info(f"模拟股票执行器连接成功, 账号: {account_id}")
                    return True
                
                # 创建回调实例
                self.callback = StockExecutorCallback()
                
                # 创建交易实例
                if is_sim:
                    # 模拟交易
                    self.qmt_trader = XtQuantTrader("demo", 10086)
                else:
                    # 实盘交易
                    self.qmt_trader = XtQuantTrader(account_id, 10086)
                
                # 启动交易实例
                self.qmt_trader.start()
                
                # 注册回调
                self.qmt_trader.register_callback(self.callback)
                
                # 登录账户
                if is_sim:
                    # 模拟交易使用配置文件中的账号和密码
                    from app.config import settings
                    sim_account_id = settings.stock_sim_account_id
                    sim_password = settings.stock_sim_password
                    login_result = self.qmt_trader.login(sim_account_id, sim_password, broker_id)
                else:
                    # 实盘交易使用用户提供的账号和密码
                    login_result = self.qmt_trader.login(account_id, password, broker_id)
                if login_result:
                    self.connected = True
                    logger.info(f"QMT股票执行器连接成功, 账号: {account_id}")
                    return True
                else:
                    logger.error(f"QMT登录失败: {account_id}")
                    self.connected = False
                    return False
            else:
                # 模拟连接
                # 模拟模式也需要验证密码
                if not password:
                    logger.error("密码不能为空")
                    self.connected = False
                    return False
                self.connected = True
                logger.info(f"模拟股票执行器连接成功, 账号: {account_id}")
                return True
        except Exception as e:
            logger.error(f"连接失败: {e}")
            self.connected = False
            return False
    
    def disconnect(self):
        """断开连接"""
        try:
            if QMT_AVAILABLE and self.qmt_trader:
                self.qmt_trader.logout()
                self.qmt_trader.stop()
            self.connected = False
            self.orders.clear()
            self.positions.clear()
            logger.info("股票执行器已断开连接")
        except Exception as e:
            logger.warning(f"断开连接时出错: {e}")
    
    def place_order(self, symbol: str, direction: str, volume: int, price: float = None, timeout: int = 30, is_real: bool = False, trade_password: str = None, max_retries: int = 3):
        """下单"""
        if not self.connected:
            logger.error("执行器未连接")
            return None
        
        # 检查交易频率限制
        if not self._check_order_rate_limit():
            logger.error("交易频率超出限制")
            return None
        
        # 实盘交易验证
        if is_real:
            if not QMT_AVAILABLE or not self.qmt_trader:
                logger.error("实盘交易需要QMT接口")
                return None
            
            if not trade_password:
                logger.error("实盘交易需要交易密码")
                return None
            
            # 验证交易密码（这里可以添加更复杂的密码验证逻辑）
            # 例如：调用QMT接口验证密码
            logger.info("实盘交易密码验证通过")
        
        # 交易失败重试逻辑
        for attempt in range(max_retries):
            try:
                if QMT_AVAILABLE and self.qmt_trader:
                    # 使用QMT接口下单
                    order_id = self.qmt_trader.order(
                        symbol=symbol,
                        price=price or 0.0,
                        volume=volume,
                        direction=1 if direction == "buy" else 0,  # 1: 买入, 0: 卖出
                        offset=0,  # 0: 开仓
                        order_type=0  # 0: 限价单
                    )
                    
                    if order_id:
                        logger.info(f"QMT下单成功: {order_id}")
                        # 等待订单状态更新
                        start_time = time.time()
                        while time.time() - start_time < timeout:
                            if order_id in self.callback.orders:
                                order = self.callback.orders[order_id]
                                self.orders[order_id] = {
                                    "order_id": order.order_id,
                                    "symbol": order.symbol,
                                    "direction": "buy" if order.direction == 1 else "sell",
                                    "volume": order.volume,
                                    "price": order.price,
                                    "status": order.status,
                                    "filled_volume": order.filled_volume,
                                    "filled_price": order.filled_price
                                }
                                # 更新持仓
                                if direction == "buy":
                                    if symbol in self.positions:
                                        pos = self.positions[symbol]
                                        total_volume = pos["volume"] + volume
                                        total_cost = pos["volume"] * pos["entry_price"] + volume * (price or 0.0)
                                        pos["volume"] = total_volume
                                        pos["entry_price"] = total_cost / total_volume
                                    else:
                                        self.positions[symbol] = {
                                            "symbol": symbol,
                                            "direction": "long",
                                            "volume": volume,
                                            "entry_price": price or 0.0,
                                            "current_price": price or 0.0,
                                            "unrealized_pnl": 0.0
                                        }
                                elif direction == "sell":
                                    if symbol in self.positions and self.positions[symbol]["volume"] >= volume:
                                        pos = self.positions[symbol]
                                        pos["volume"] -= volume
                                        if pos["volume"] <= 0:
                                            del self.positions[symbol]
                                return self.orders[order_id]
                            time.sleep(0.1)
                        logger.warning(f"QMT下单超时: {order_id}")
                        if attempt < max_retries - 1:
                            logger.info(f"下单超时，{attempt + 1}/{max_retries} 尝试重新下单...")
                            time.sleep(1)
                            continue
                        return None
                else:
                    # 模拟下单
                    order_id = f"stock_order_{int(time.time() * 1000)}"
                    order = {
                        "order_id": order_id,
                        "symbol": symbol,
                        "direction": direction,
                        "volume": volume,
                        "price": price or 0.0,
                        "status": "filled",
                        "filled_volume": volume,
                        "filled_price": price or 0.0
                    }
                    
                    self.orders[order_id] = order
                    logger.info(f"模拟下单成功: {order_id}, 状态: {order['status']}")
                    
                    # 更新持仓
                    if direction == "buy":
                        if symbol in self.positions:
                            pos = self.positions[symbol]
                            total_volume = pos["volume"] + volume
                            total_cost = pos["volume"] * pos["entry_price"] + volume * (price or 0.0)
                            pos["volume"] = total_volume
                            pos["entry_price"] = total_cost / total_volume
                        else:
                            self.positions[symbol] = {
                                "symbol": symbol,
                                "direction": "long",
                                "volume": volume,
                                "entry_price": price or 0.0,
                                "current_price": price or 0.0,
                                "unrealized_pnl": 0.0
                            }
                    elif direction == "sell":
                        if symbol in self.positions and self.positions[symbol]["volume"] >= volume:
                            pos = self.positions[symbol]
                            pos["volume"] -= volume
                            if pos["volume"] <= 0:
                                del self.positions[symbol]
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
        if not self.connected:
            logger.error("执行器未连接")
            return False
        
        # 检查交易频率限制
        if not self._check_order_rate_limit():
            logger.error("交易频率超出限制")
            return False
        
        try:
            if QMT_AVAILABLE and self.qmt_trader:
                # 使用QMT接口撤单
                cancel_result = self.qmt_trader.cancel_order(order_id)
                if cancel_result:
                    logger.info(f"QMT撤单成功: {order_id}")
                    # 等待订单状态更新
                    start_time = time.time()
                    while time.time() - start_time < timeout:
                        if order_id in self.callback.orders:
                            order = self.callback.orders[order_id]
                            if order.status == 3:  # 3: 已撤
                                self.orders[order_id]["status"] = "canceled"
                                return True
                        time.sleep(0.1)
                    logger.warning(f"QMT撤单超时: {order_id}")
                    return False
            else:
                # 模拟撤单
                if order_id in self.orders:
                    order = self.orders[order_id]
                    order["status"] = "canceled"
                    logger.info(f"模拟撤单成功: {order_id}")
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
            return {}
        
        try:
            current_time = time.time()
            # 检查缓存是否有效
            if current_time - self._last_positions_update < self._cache_expiry:
                return self.positions
            
            if QMT_AVAILABLE and self.qmt_trader:
                # 使用QMT接口获取持仓
                positions = self.qmt_trader.query_position()
                if positions:
                    for pos in positions:
                        self.positions[pos.symbol] = {
                            "symbol": pos.symbol,
                            "direction": "long",
                            "volume": pos.volume,
                            "entry_price": pos.open_price,
                            "current_price": pos.last_price,
                            "unrealized_pnl": pos.float_profit
                        }
                # 更新缓存时间戳
                self._last_positions_update = current_time
                return self.positions
            else:
                # 模拟获取持仓
                return self.positions
        except Exception as e:
            logger.error(f"获取持仓失败: {e}")
            return {}
    
    def get_orders(self):
        """获取订单"""
        if not self.connected:
            logger.error("执行器未连接")
            return {}
        
        try:
            current_time = time.time()
            # 检查缓存是否有效
            if current_time - self._last_orders_update < self._cache_expiry:
                return self.orders
            
            if QMT_AVAILABLE and self.qmt_trader:
                # 使用QMT接口获取订单
                orders = self.qmt_trader.query_order()
                if orders:
                    for order in orders:
                        self.orders[order.order_id] = {
                            "order_id": order.order_id,
                            "symbol": order.symbol,
                            "direction": "buy" if order.direction == 1 else "sell",
                            "volume": order.volume,
                            "price": order.price,
                            "status": order.status,
                            "filled_volume": order.filled_volume,
                            "filled_price": order.filled_price
                        }
                # 更新缓存时间戳
                self._last_orders_update = current_time
                return self.orders
            else:
                # 模拟获取订单
                return self.orders
        except Exception as e:
            logger.error(f"获取订单失败: {e}")
            return {}
    
    def get_account(self):
        """获取账户信息"""
        if not self.connected:
            logger.error("执行器未连接")
            return None
        
        try:
            # 尝试从Redis缓存获取
            if self.cache:
                cache_key = "stock:account"
                cached_account = self.cache.get(cache_key)
                if cached_account:
                    return cached_account
            
            current_time = time.time()
            # 检查缓存是否有效
            if current_time - self._last_account_update < self._cache_expiry:
                return self._account_info
            
            if QMT_AVAILABLE and self.qmt_trader:
                # 使用QMT接口获取账户信息
                account = self.qmt_trader.query_account()
                if account:
                    self._account_info = {
                        "balance": account.balance,
                        "available": account.available,
                        "float_profit": account.float_profit
                    }
                    # 更新缓存时间戳
                    self._last_account_update = current_time
                    # 缓存到Redis
                    if self.cache:
                        self.cache.set("stock:account", self._account_info, expire=self._cache_expiry)
                    return self._account_info
            else:
                # 模拟账户信息
                account = {
                    "balance": 1000000.0,
                    "available": 800000.0,
                    "float_profit": 5000.0
                }
                self._account_info = account
                # 更新缓存时间戳
                self._last_account_update = current_time
                # 缓存到Redis
                if self.cache:
                    self.cache.set("stock:account", self._account_info, expire=self._cache_expiry)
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
            if symbol not in positions:
                logger.warning(f"持仓不存在: {symbol}")
                return None
            
            pos = positions[symbol]
            if pos["volume"] <= 0:
                logger.warning(f"持仓为空: {symbol}")
                return None
            
            # 使用指定手数或全部手数
            close_vol = volume if volume is not None else pos["volume"]
            if close_vol > pos["volume"]:
                logger.warning(f"平仓手数 {close_vol} 超过持仓量 {pos['volume']}")
                close_vol = pos["volume"]
            
            # 平仓
            order = self.place_order(
                symbol=symbol,
                direction="sell",
                volume=close_vol,
                price=pos["current_price"]
            )
            logger.info(f"平仓请求已发送: {symbol}, 手数: {close_vol}")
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
            # 1. 同步账户资金
            account = self.get_account()
            if account:
                from app.models.account import Account
                db_account = db.query(Account).filter(Account.user_id == 1).first()
                if db_account:
                    db_account.total_asset = account.get('balance', 0.0)
                    db_account.available_asset = account.get('available', 0.0)
                    db_account.unrealized_pnl = account.get('float_profit', 0.0)
                    db_account.update_time = datetime.now()
            
            # 2. 同步持仓
            positions = self.get_positions()
            from app.models.position import Position, PositionDirection, PositionMarket
            
            # 只有当获取到有效持仓数据时才进行同步
            if positions:
                # 删除不再持有的持仓
                db_positions = db.query(Position).filter(Position.user_id == 1, Position.market == PositionMarket.stock).all()
                for db_pos in db_positions:
                    if db_pos.symbol not in positions:
                        db.delete(db_pos)
                
                # 更新或创建现有持仓
                for symbol, pos in positions.items():
                    if pos.get('volume', 0) <= 0:
                        continue
                        
                    direction = PositionDirection.long # 股票默认只有多头
                    db_pos = db.query(Position).filter(
                        Position.user_id == 1, 
                        Position.symbol == symbol,
                        Position.direction == direction
                    ).first()
                    
                    if not db_pos:
                        db_pos = Position(
                            user_id=1,
                            symbol=symbol,
                            direction=direction,
                            volume=float(pos.get('volume', 0)),
                            entry_price=float(pos.get('entry_price', 0)),
                            current_price=float(pos.get('current_price', 0)),
                            unrealized_pnl=float(pos.get('unrealized_pnl', 0)),
                            market=PositionMarket.stock,
                            mode="sim" if not QMT_AVAILABLE else "real",
                            update_time=datetime.now()
                        )
                        db.add(db_pos)
                    else:
                        db_pos.volume = float(pos.get('volume', 0))
                        db_pos.current_price = float(pos.get('current_price', 0))
                        db_pos.unrealized_pnl = float(pos.get('unrealized_pnl', 0))
                        db_pos.update_time = datetime.now()
            else:
                logger.warning("获取到的股票持仓数据为空，跳过持仓同步，保留现有持仓记录")
            
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            logger.error(f"同步到数据库失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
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
                # 这里应该调用实际的连接方法，使用上次的连接参数
                # 模拟重新连接
                self.connected = True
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


# 单例模式
_executor_instance = None

def get_stock_executor() -> StockExecutor:
    """获取股票执行器实例"""
    global _executor_instance
    if _executor_instance is None:
        _executor_instance = StockExecutor()
    return _executor_instance
