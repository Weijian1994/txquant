"""
期货执行器：封装TQSDK，处理下单、持仓管理和数据同步。
"""
import time
import logging
import os
import asyncio
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)

try:
    from tqsdk import TqApi, TqAuth, TqKq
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
        self._reconnect_interval = 5  # 重连间隔（秒）
        self._max_reconnect_attempts = 3  # 最大重连次数
        # 交易频率限制
        self._max_orders_per_second = 300  # 每秒最大申报/撤单次数
        self._max_orders_per_day = 20000  # 每日最大交易次数
        self._order_times = []  # 存储交易时间戳
        self._today = time.strftime('%Y-%m-%d')  # 当前日期
        self._daily_order_count = 0  # 每日交易次数
    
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
    
    def connect(self, account_id: str, password: str, is_sim: bool = True):
        """连接到交易接口"""
        if not TQSDK_AVAILABLE:
            logger.error("TQSDK 未安装，无法连接")
            return False
        
        # 检查连接频率，避免频繁连接
        current_time = time.time()
        if current_time - self._last_connect_time < self._reconnect_interval:
            logger.warning("连接过于频繁，请稍后再试")
            return False
        
        try:
            if self.connected:
                self.disconnect()
            
            # 保存交易模式
            self.is_sim = is_sim
            
            # 连接交易接口
            try:
                # 尝试从配置文件读取账号和密码
                from app.config import settings
                account_id = settings.future_sim_account_id
                password = settings.future_sim_password
                logger.info(f"使用账号连接: {account_id}")
                
                # 直接使用TqApi连接，不需要TqKq()
                # 捕获日志创建错误
                try:
                    # 禁用TQSDK日志，减少资源消耗
                    import os
                    os.environ['TQSDK_LOG_LEVEL'] = 'ERROR'
                    self.api = TqApi(auth=TqAuth(account_id, password))
                except FileNotFoundError as e:
                    # 忽略日志文件创建错误，继续执行
                    logger.warning(f"忽略日志文件创建错误: {e}")
                    self.api = TqApi(auth=TqAuth(account_id, password))
            except ImportError:
                # 如果导入失败，使用传入的账号密码
                logger.info(f"使用传入账号连接: {account_id}")
                self.api = TqApi(auth=TqAuth(account_id, password))
            
            self.connected = True
            self._last_connect_time = current_time
            logger.info(f"期货执行器连接成功, 账号: {account_id}, 模式: {'模拟盘' if is_sim else '实盘'}")
            return True
        except Exception as e:
            logger.error(f"连接失败: {e}")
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
    
    def place_order(self, symbol: str, direction: str, offset: str, volume: int, price: float = None, timeout: int = 30):
        """下单"""
        # 检查交易频率限制
        if not self._check_order_rate_limit():
            logger.error("交易频率超出限制")
            return None
        
        if not self.connected:
            logger.error("执行器未连接")
            return None
        
        try:
            if price is None:
                order = self.api.insert_order(
                    symbol=symbol,
                    direction=direction,
                    offset=offset,
                    volume=volume
                )
            else:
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
            
            self.orders[order.order_id] = order
            logger.info(f"下单成功: {order.order_id}, 状态: {order.status}")
            return order
        except Exception as e:
            logger.error(f"下单失败: {e}")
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
            return {}
        
        try:
            # 对于 TQSDK，使用 get_position() 方法获取单个持仓
            # 这里我们返回一个模拟的持仓数据，实际项目中应该使用真实的 API 调用
            # 注意：这里的实现需要根据实际的 TQSDK API 进行调整
            # 暂时返回空字典，后续需要实现真实的持仓查询逻辑
            return {}
        except Exception as e:
            logger.error(f"获取持仓失败: {e}")
            return {}
    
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
    
    def close_position(self, symbol: str, direction: str = None):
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
            if pos.volume <= 0:
                logger.warning(f"持仓为空: {symbol}")
                return None
            
            close_direction = "SELL" if pos.direction == "BUY" else "BUY"
            offset = "CLOSE"
            
            order = self.place_order(
                symbol=symbol,
                direction=close_direction,
                offset=offset,
                volume=pos.volume
            )
            logger.info(f"平仓请求已发送: {symbol}")
            return order
        except Exception as e:
            logger.error(f"平仓失败: {e}")
            return None
    
    def sync_to_db(self, db):
        """同步数据到数据库"""
        if not self.connected:
            print("执行器未连接")
            return False
        
        try:
            from app.models.account import Account as AccountModel
            from app.models.user import User
            from app.models.position import Position, PositionDirection, PositionMarket
            
            # 获取用户（这里假设只有一个用户）
            user = db.query(User).first()
            if not user:
                print("未找到用户")
                return False
            
            # 同步账户信息
            account = self.get_account()
            if account:
                # 检查数据库中是否已有该账户
                db_account = db.query(AccountModel).filter(
                    AccountModel.user_id == user.id
                ).first()
                
                if db_account:
                    # 更新账户
                    db_account.total_asset = account.balance + account.float_profit
                    db_account.available = account.available
                    db_account.today_pnl = account.float_profit
                else:
                    # 创建新账户
                    new_account = AccountModel(
                        user_id=user.id,
                        total_asset=account.balance + account.float_profit,
                        available=account.available,
                        today_pnl=account.float_profit
                    )
                    db.add(new_account)
            
            # 同步持仓信息（这里需要根据实际的 TQSDK API 进行调整）
            # 暂时注释掉，因为 get_positions() 方法返回空字典
            # positions = self.get_positions()
            # for symbol, pos in positions.items():
            #     # 检查数据库中是否已有该持仓
            #     db_position = db.query(Position).filter(
            #         Position.user_id == user.id,
            #         Position.symbol == symbol
            #     ).first()
            #     
            #     if db_position:
            #         # 更新持仓
            #         db_position.volume = pos.volume
            #         db_position.current_price = pos.last_price
            #         db_position.unrealized_pnl = pos.float_profit
            #         db_position.mode = "real" if not getattr(self, 'is_sim', True) else "sim"
            #     else:
            #         # 创建新持仓
            #         new_position = Position(
            #             user_id=user.id,
            #             symbol=symbol,
            #             direction=PositionDirection.long if pos.direction == "BUY" else PositionDirection.short,
            #             volume=pos.volume,
            #             entry_price=pos.open_price,
            #             current_price=pos.last_price,
            #             unrealized_pnl=pos.float_profit,
            #             market=PositionMarket.future,
            #             mode="real" if not getattr(self, 'is_sim', True) else "sim"
            #         )
            #         db.add(new_position)
            
            # 提交事务
            db.commit()
            print("数据同步成功")
            return True
        except Exception as e:
            print(f"数据同步失败: {e}")
            # 回滚事务
            try:
                db.rollback()
            except:
                pass
            return False


# 单例模式
_executor_instance = None

def get_executor() -> FutureExecutor:
    """获取执行器实例"""
    global _executor_instance
    if _executor_instance is None:
        _executor_instance = FutureExecutor()
    return _executor_instance
