"""
股票执行器：处理股票交易、持仓管理和数据同步。
"""
import time
import logging
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)


class StockExecutor:
    """股票执行器"""
    
    def __init__(self):
        self.connected = False
        self.orders: Dict[str, Dict] = {}
        self.positions: Dict[str, Dict] = {}
        self._account_info = None
    
    def connect(self, account_id: str, password: str, is_sim: bool = True):
        """连接到交易接口"""
        try:
            # 模拟连接，实际需要对接真实的股票交易接口
            self.connected = True
            logger.info(f"股票执行器连接成功, 账号: {account_id}")
            return True
        except Exception as e:
            logger.error(f"连接失败: {e}")
            self.connected = False
            return False
    
    def disconnect(self):
        """断开连接"""
        try:
            self.connected = False
            self.orders.clear()
            self.positions.clear()
            logger.info("股票执行器已断开连接")
        except Exception as e:
            logger.warning(f"断开连接时出错: {e}")
    
    def place_order(self, symbol: str, direction: str, volume: int, price: float = None, timeout: int = 30):
        """下单"""
        if not self.connected:
            logger.error("执行器未连接")
            return None
        
        try:
            # 模拟下单，实际需要调用真实的股票交易接口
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
            logger.info(f"下单成功: {order_id}, 状态: {order['status']}")
            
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
            return None
    
    def cancel_order(self, order_id: str, timeout: int = 10):
        """撤单"""
        if not self.connected:
            logger.error("执行器未连接")
            return False
        
        try:
            if order_id in self.orders:
                order = self.orders[order_id]
                order["status"] = "canceled"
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
            # 模拟获取持仓，实际需要从真实接口获取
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
            # 模拟获取订单，实际需要从真实接口获取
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
            # 模拟账户信息，实际需要从真实接口获取
            account = {
                "balance": 1000000.0,
                "available": 800000.0,
                "float_profit": 5000.0
            }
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
            if pos["volume"] <= 0:
                logger.warning(f"持仓为空: {symbol}")
                return None
            
            # 平仓
            order = self.place_order(
                symbol=symbol,
                direction="sell",
                volume=pos["volume"],
                price=pos["current_price"]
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
            from app.models.position import Position as PositionModel, PositionMarket
            from app.models.order import Order as OrderModel, OrderStatus, OrderDirection, Market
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
                    db_pos.volume = pos["volume"]
                    db_pos.direction = pos["direction"]
                    db_pos.entry_price = pos["entry_price"]
                    db_pos.current_price = pos["current_price"]
                    db_pos.unrealized_pnl = pos["unrealized_pnl"]
                else:
                    # 创建新持仓
                    new_pos = PositionModel(
                        user_id=user.id,
                        symbol=symbol,
                        direction=pos["direction"],
                        volume=pos["volume"],
                        entry_price=pos["entry_price"],
                        current_price=pos["current_price"],
                        unrealized_pnl=pos["unrealized_pnl"],
                        market=PositionMarket.stock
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
                        symbol=order["symbol"],
                        direction=OrderDirection.buy if order["direction"] == "buy" else OrderDirection.sell,
                        volume=order["volume"],
                        price=order["price"],
                        status=OrderStatus.filled,
                        market=Market.stock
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
                    db_account.total_asset = account["balance"] + account["float_profit"]
                    db_account.available = account["available"]
                else:
                    # 创建新账户
                    new_account = AccountModel(
                        user_id=user.id,
                        total_asset=account["balance"] + account["float_profit"],
                        available=account["available"]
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

def get_stock_executor() -> StockExecutor:
    """获取股票执行器实例"""
    global _executor_instance
    if _executor_instance is None:
        _executor_instance = StockExecutor()
    return _executor_instance
