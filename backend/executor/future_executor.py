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

# 创建TQSDK日志目录
try:
    user_profile = os.environ.get('USERPROFILE', os.path.expanduser('~'))
    tqsdk_dir = os.path.join(user_profile, '.tqsdk')
    logs_dir = os.path.join(tqsdk_dir, 'logs')
    os.makedirs(logs_dir, exist_ok=True)
    logger.info(f"创建TQSDK日志目录: {logs_dir}")
except Exception as e:
    logger.warning(f"创建TQSDK日志目录失败: {e}")


class FutureExecutor:
    """期货执行器"""
    
    def __init__(self):
        self.api = None
        self.connected = False
        self.orders: Dict[str, Order] = {}
        self.positions: Dict[str, Position] = {}
        self._account_info = None
    
    def connect(self, account_id: str, password: str, is_sim: bool = True):
        """连接到交易接口"""
        if not TQSDK_AVAILABLE:
            logger.error("TQSDK 未安装，无法连接")
            return False
        
        try:
            if self.connected:
                self.disconnect()
            
            if is_sim:
                self.api = TqApi(TqKq(), auth=TqAuth(account_id, password))
            else:
                self.api = TqApi(auth=TqAuth(account_id, password))
            
            self.api.start()
            self.connected = True
            logger.info(f"期货执行器连接成功, 账号: {account_id}")
            return True
        except Exception as e:
            logger.error(f"连接失败: {e}")
            self.connected = False
            self.api = None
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
        self.orders.clear()
        self.positions.clear()
    
    def place_order(self, symbol: str, direction: str, offset: str, volume: int, price: float = None, timeout: int = 30):
        """下单"""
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
                    price=price
                )
            
            start_time = time.time()
            while order.status == "ALIVE":
                if time.time() - start_time > timeout:
                    logger.warning(f"下单超时: {order.order_id}")
                    break
                self.api.wait_update()
            
            self.orders[order.order_id] = order
            logger.info(f"下单成功: {order.order_id}, 状态: {order.status}")
            return order
        except Exception as e:
            logger.error(f"下单失败: {e}")
            return None
    
    def cancel_order(self, order_id: str, timeout: int = 10):
        """撤单"""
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
                    self.api.wait_update()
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
            positions = self.api.get_positions()
            self.positions = positions
            return positions
        except Exception as e:
            logger.error(f"获取持仓失败: {e}")
            return {}
    
    def get_orders(self):
        """获取订单"""
        if not self.connected:
            logger.error("执行器未连接")
            return {}
        
        try:
            orders = self.api.get_orders()
            self.orders = orders
            return orders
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
            from app.models.position import Position as PositionModel
            from app.models.order import Order as OrderModel
            from app.models.account import Account as AccountModel
            from app.models.user import User
            
            # 获取用户（这里假设只有一个用户）
            user = db.query(User).first()
            if not user:
                print("未找到用户")
                return False
            
            # 同步持仓
            positions = self.get_positions()
            for symbol, pos in positions.items():
                # 检查数据库中是否已有该持仓
                db_pos = db.query(PositionModel).filter(
                    PositionModel.user_id == user.id,
                    PositionModel.symbol == symbol
                ).first()
                
                if db_pos:
                    # 更新持仓
                    db_pos.volume = pos.volume
                    db_pos.direction = pos.direction
                    db_pos.entry_price = pos.open_price
                    db_pos.current_price = pos.last_price
                    db_pos.unrealized_pnl = pos.float_profit
                else:
                    # 创建新持仓
                    from app.models.position import PositionMarket
                    new_pos = PositionModel(
                        user_id=user.id,
                        symbol=symbol,
                        direction=pos.direction,
                        volume=pos.volume,
                        entry_price=pos.open_price,
                        current_price=pos.last_price,
                        unrealized_pnl=pos.float_profit,
                        market=PositionMarket.future
                    )
                    db.add(new_pos)
            
            # 同步订单
            orders = self.get_orders()
            for order_id, order in orders.items():
                # 检查数据库中是否已有该订单
                db_order = db.query(OrderModel).filter(
                    OrderModel.user_id == user.id,
                    OrderModel.order_id == order_id
                ).first()
                
                if not db_order:
                    # 创建新订单
                    new_order = OrderModel(
                        user_id=user.id,
                        order_id=order_id,
                        symbol=order.instrument_id,
                        direction=order.direction,
                        offset=order.offset,
                        volume=order.volume,
                        price=order.limit_price,
                        status=order.status,
                        market="future"
                    )
                    db.add(new_order)
            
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
                else:
                    # 创建新账户
                    new_account = AccountModel(
                        user_id=user.id,
                        total_asset=account.balance + account.float_profit,
                        available=account.available
                    )
                    db.add(new_account)
            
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
