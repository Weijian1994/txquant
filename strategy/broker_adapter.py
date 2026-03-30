"""
券商API适配器
支持股票(QMT)和期货(CTP)的对接
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Callable
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class BrokerAdapter(ABC):
    """券商API适配器基类"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.is_connected = False
        self.order_callback: Optional[Callable] = None
        
    @abstractmethod
    def connect(self) -> bool:
        """连接券商API"""
        pass
    
    @abstractmethod
    def disconnect(self) -> bool:
        """断开连接"""
        pass
    
    @abstractmethod
    def send_order(self, symbol: str, direction: str, price: float, volume: float, 
                   order_type: str = "LIMIT") -> Dict:
        """发送订单"""
        pass
    
    @abstractmethod
    def cancel_order(self, order_id: str) -> Dict:
        """撤销订单"""
        pass
    
    @abstractmethod
    def query_order(self, order_id: str) -> Dict:
        """查询订单状态"""
        pass
    
    @abstractmethod
    def query_position(self, symbol: Optional[str] = None) -> List[Dict]:
        """查询持仓"""
        pass
    
    @abstractmethod
    def query_account(self) -> Dict:
        """查询账户资金"""
        pass
    
    def set_order_callback(self, callback: Callable):
        """设置订单状态变更回调"""
        self.order_callback = callback
    
    def _on_order_update(self, order_info: Dict):
        """订单状态更新回调"""
        if self.order_callback:
            self.order_callback(order_info)


class QMTAdapter(BrokerAdapter):
    """QMT(迅投)适配器 - 股票交易"""
    
    def __init__(self, config: Dict):
        super().__init__(config)
        self.xt_trader = None
        self.account_id = config.get("account_id")
        self.path = config.get("path", "D:\\QMT")
        
    def connect(self) -> bool:
        """连接QMT"""
        try:
            # 导入QMT的Python接口
            from xtquant import xttrader
            from xtquant import xtconstant
            
            # 创建交易对象
            self.xt_trader = xttrader.XtQuantTrader(self.path, self.account_id)
            
            # 注册回调
            self.xt_trader.register_callback(self)
            
            # 启动交易线程
            self.xt_trader.start()
            
            # 连接交易服务器
            connect_result = self.xt_trader.connect()
            if connect_result == 0:
                self.is_connected = True
                logger.info(f"QMT连接成功: {self.account_id}")
                return True
            else:
                logger.error(f"QMT连接失败: {connect_result}")
                return False
                
        except Exception as e:
            logger.error(f"QMT连接异常: {e}")
            return False
    
    def disconnect(self) -> bool:
        """断开QMT连接"""
        if self.xt_trader:
            self.xt_trader.stop()
            self.is_connected = False
            logger.info("QMT已断开")
        return True
    
    def send_order(self, symbol: str, direction: str, price: float, volume: float,
                   order_type: str = "LIMIT") -> Dict:
        """发送股票订单"""
        try:
            from xtquant import xtconstant
            
            # 转换方向
            if direction == "BUY":
                order_side = xtconstant.STOCK_BUY
            else:
                order_side = xtconstant.STOCK_SELL
            
            # 转换订单类型
            if order_type == "LIMIT":
                price_type = xtconstant.FIX_PRICE
            else:
                price_type = xtconstant.LATEST_PRICE
            
            # 发送订单
            order_id = self.xt_trader.order_stock(
                self.account_id,
                symbol,
                order_side,
                int(volume),  # 股票以股为单位
                price_type,
                price
            )
            
            return {
                "status": "submitted",
                "order_id": str(order_id),
                "symbol": symbol,
                "direction": direction,
                "price": price,
                "volume": volume
            }
            
        except Exception as e:
            logger.error(f"发送订单失败: {e}")
            return {"status": "failed", "reason": str(e)}
    
    def cancel_order(self, order_id: str) -> Dict:
        """撤销股票订单"""
        try:
            result = self.xt_trader.cancel_order_stock(self.account_id, int(order_id))
            return {"status": "success" if result == 0 else "failed", "order_id": order_id}
        except Exception as e:
            logger.error(f"撤单失败: {e}")
            return {"status": "failed", "reason": str(e)}
    
    def query_order(self, order_id: str) -> Dict:
        """查询股票订单状态"""
        try:
            # 查询当日委托
            orders = self.xt_trader.query_stock_orders(self.account_id, 1)  # 1表示当日
            for order in orders:
                if str(order.order_id) == order_id:
                    return {
                        "order_id": order_id,
                        "symbol": order.stock_code,
                        "status": self._convert_order_status(order.order_status),
                        "filled_volume": order.traded_qty,
                        "filled_price": order.traded_price,
                        "remaining_volume": order.order_volume - order.traded_qty
                    }
            return {"status": "not_found"}
        except Exception as e:
            logger.error(f"查询订单失败: {e}")
            return {"status": "error", "reason": str(e)}
    
    def query_position(self, symbol: Optional[str] = None) -> List[Dict]:
        """查询股票持仓"""
        try:
            positions = self.xt_trader.query_stock_positions(self.account_id)
            result = []
            for pos in positions:
                if symbol is None or pos.stock_code == symbol:
                    result.append({
                        "symbol": pos.stock_code,
                        "volume": pos.volume,  # 总持仓
                        "available": pos.can_use_volume,  # 可用持仓
                        "avg_price": pos.open_price,  # 开仓均价
                        "market_value": pos.market_value  # 市值
                    })
            return result
        except Exception as e:
            logger.error(f"查询持仓失败: {e}")
            return []
    
    def query_account(self) -> Dict:
        """查询股票账户资金"""
        try:
            account = self.xt_trader.query_stock_asset(self.account_id)
            return {
                "total_asset": account.total_asset,
                "cash": account.cash,
                "market_value": account.market_value,
                "frozen_cash": account.frozen_cash
            }
        except Exception as e:
            logger.error(f"查询账户失败: {e}")
            return {}
    
    def _convert_order_status(self, status: int) -> str:
        """转换QMT订单状态"""
        from xtquant import xtconstant
        
        status_map = {
            xtconstant.ORDER_UNREPORTED: "pending",
            xtconstant.ORDER_WAIT_REPORTING: "pending",
            xtconstant.ORDER_REPORTED: "submitted",
            xtconstant.ORDER_PARTIALLY_FILLED: "partial_filled",
            xtconstant.ORDER_FILLED: "filled",
            xtconstant.ORDER_CANCELED: "cancelled",
            xtconstant.ORDER_PARTIALLY_CANCELED: "partial_cancelled"
        }
        return status_map.get(status, "unknown")
    
    # QMT回调函数
    def on_stock_order(self, order):
        """订单状态更新回调"""
        order_info = {
            "order_id": str(order.order_id),
            "symbol": order.stock_code,
            "status": self._convert_order_status(order.order_status),
            "filled_volume": order.traded_qty,
            "filled_price": order.traded_price,
            "timestamp": datetime.now()
        }
        self._on_order_update(order_info)
    
    def on_stock_trade(self, trade):
        """成交回调"""
        trade_info = {
            "order_id": str(trade.order_id),
            "symbol": trade.stock_code,
            "trade_volume": trade.traded_qty,
            "trade_price": trade.traded_price,
            "timestamp": datetime.now()
        }
        self._on_order_update(trade_info)


class CTPAdapter(BrokerAdapter):
    """CTP(上期技术)适配器 - 期货交易"""
    
    def __init__(self, config: Dict):
        super().__init__(config)
        self.api = None
        self.broker_id = config.get("broker_id")
        self.investor_id = config.get("investor_id")
        self.password = config.get("password")
        self.front_address = config.get("front_address")
        
        # 连接状态
        self.connected = False
        self.authenticated = False
        self.login_success = False
        
        # 异步回调数据
        self.order_data = {}
        self.position_data = []
        self.account_data = {}
        
        # 同步锁和事件
        import threading
        self.connect_event = threading.Event()
        self.query_events = {}
    
    def connect(self, max_retry=3) -> bool:
        """连接CTP"""
        for retry in range(max_retry):
            try:
                # 重置连接状态
                self.connected = False
                self.authenticated = False
                self.login_success = False
                self.connect_event.clear()
                
                # 导入CTP的Python接口
                from vnpy_ctp import MdApi, TdApi
                
                # 创建交易API
                self.api = TdApi()
                
                # 注册前置机地址
                self.api.registerFront(self.front_address)
                
                # 注册回调
                self.api.registerSpi(self)
                
                # 初始化
                self.api.init()
                
                # 等待连接和认证
                logger.info(f"等待CTP连接... (尝试 {retry+1}/{max_retry})")
                if not self.connect_event.wait(timeout=30):
                    logger.error("CTP连接超时")
                    if retry < max_retry - 1:
                        logger.info("尝试重新连接...")
                        continue
                    return False
                
                if not self.connected:
                    logger.error("CTP连接失败")
                    if retry < max_retry - 1:
                        logger.info("尝试重新连接...")
                        continue
                    return False
                
                if not self.authenticated:
                    logger.error("CTP认证失败")
                    if retry < max_retry - 1:
                        logger.info("尝试重新连接...")
                        continue
                    return False
                
                if not self.login_success:
                    logger.error("CTP登录失败")
                    if retry < max_retry - 1:
                        logger.info("尝试重新连接...")
                        self.disconnect()  # 清理资源
                        continue
                    self.disconnect()  # 清理资源
                    return False
                
                self.is_connected = True
                logger.info(f"CTP连接成功: {self.investor_id}")
                return True
                
            except Exception as e:
                logger.error(f"CTP连接异常: {e}")
                self.connect_event.set()  # 确保事件被设置，避免无限等待
                self.disconnect()  # 清理资源
                if retry < max_retry - 1:
                    logger.info("尝试重新连接...")
                    continue
                return False
    
    def disconnect(self) -> bool:
        """断开CTP连接"""
        if self.api:
            self.api.release()
            self.is_connected = False
            logger.info("CTP已断开")
        return True
    
    def send_order(self, symbol: str, direction: str, price: float, volume: float,
                   order_type: str = "LIMIT") -> Dict:
        """发送期货订单"""
        try:
            from vnpy_ctp import TdApi
            
            # 转换方向
            if direction == "BUY":
                direction_type = TdApi.DIRECTION_LONG
            else:
                direction_type = TdApi.DIRECTION_SHORT
            
            # 根据持仓情况判断开平方向
            offset_type = self._determine_offset_type(symbol, direction_type)
            
            # 转换订单类型
            if order_type == "LIMIT":
                price_type = TdApi.PRICETYPE_LIMITPRICE
            else:
                price_type = TdApi.PRICETYPE_MARKETPRICE
            
            # 发送订单
            order_req = {
                "symbol": symbol,
                "exchange": self._get_exchange(symbol),
                "direction": direction_type,
                "offset": offset_type,
                "price": price,
                "volume": int(volume),
                "price_type": price_type
            }
            
            order_id = self.api.reqOrderInsert(order_req, 0)
            
            return {
                "status": "submitted",
                "order_id": str(order_id),
                "symbol": symbol,
                "direction": direction,
                "price": price,
                "volume": volume
            }
            
        except Exception as e:
            logger.error(f"发送订单失败: {e}")
            return {"status": "failed", "reason": str(e)}
    
    def cancel_order(self, order_id: str) -> Dict:
        """撤销期货订单"""
        try:
            cancel_req = {
                "order_id": order_id,
                "exchange": ""
            }
            self.api.reqOrderAction(cancel_req, 0)
            return {"status": "success", "order_id": order_id}
        except Exception as e:
            logger.error(f"撤单失败: {e}")
            return {"status": "failed", "reason": str(e)}
    
    def query_order(self, order_id: str) -> Dict:
        """查询期货订单状态"""
        try:
            import threading
            
            # 创建查询事件
            event = threading.Event()
            self.query_events["order"] = event
            self.order_data = {}
            
            # 查询当日委托
            req = {}
            if order_id:
                req["order_id"] = order_id
            
            self.api.reqQryOrder(req, 0)
            
            # 等待回调
            if not event.wait(timeout=10):
                logger.error("查询订单超时")
                return {"status": "error", "reason": "查询超时"}
            
            # 返回查询结果
            if order_id in self.order_data:
                return self.order_data[order_id]
            else:
                return {"status": "not_found"}
                
        except Exception as e:
            logger.error(f"查询订单失败: {e}")
            return {"status": "error", "reason": str(e)}
    
    def query_position(self, symbol: Optional[str] = None) -> List[Dict]:
        """查询期货持仓"""
        try:
            import threading
            
            # 创建查询事件
            event = threading.Event()
            self.query_events["position"] = event
            self.position_data = []
            
            # 查询持仓
            req = {}
            if symbol:
                req["symbol"] = symbol
            
            self.api.reqQryInvestorPosition(req, 0)
            
            # 等待回调
            if not event.wait(timeout=10):
                logger.error("查询持仓超时")
                return []
            
            # 返回查询结果
            return self.position_data
            
        except Exception as e:
            logger.error(f"查询持仓失败: {e}")
            return []
    
    def query_account(self) -> Dict:
        """查询期货账户资金"""
        try:
            import threading
            
            # 创建查询事件
            event = threading.Event()
            self.query_events["account"] = event
            self.account_data = {}
            
            # 查询账户
            self.api.reqQryTradingAccount({}, 0)
            
            # 等待回调
            if not event.wait(timeout=10):
                logger.error("查询账户超时")
                return {}
            
            # 返回查询结果
            return self.account_data
            
        except Exception as e:
            logger.error(f"查询账户失败: {e}")
            return {}
    
    def _get_exchange(self, symbol: str) -> str:
        """根据品种代码获取交易所"""
        # 简化处理，实际需要根据品种前缀判断
        if symbol.startswith("IF") or symbol.startswith("IC") or symbol.startswith("IH"):
            return "CFFEX"
        elif symbol.startswith("rb") or symbol.startswith("hc"):
            return "SHFE"
        elif symbol.startswith("m") or symbol.startswith("y"):
            return "DCE"
        elif symbol.startswith("SR") or symbol.startswith("CF"):
            return "CZCE"
        else:
            return "SHFE"
    
    def _determine_offset_type(self, symbol: str, direction_type: int) -> int:
        """根据持仓情况判断开平方向"""
        from vnpy_ctp import TdApi
        
        try:
            # 查询当前持仓
            positions = self.query_position(symbol)
            
            # 检查是否有持仓及持仓方向
            has_same_direction_position = False
            for pos in positions:
                if pos.get("symbol") == symbol:
                    # 检查持仓方向与订单方向是否一致
                    pos_direction = pos.get("direction")
                    if direction_type == TdApi.DIRECTION_LONG and pos_direction == "BUY":
                        has_same_direction_position = True
                    elif direction_type == TdApi.DIRECTION_SHORT and pos_direction == "SELL":
                        has_same_direction_position = True
                    break
            
            # 根据方向和持仓情况判断开平方向
            if direction_type == TdApi.DIRECTION_LONG:
                # 买入：如果已有多仓则平仓，否则开仓
                return TdApi.OFFSET_CLOSE if has_same_direction_position else TdApi.OFFSET_OPEN
            else:
                # 卖出：如果已有空仓则平仓，否则开仓
                return TdApi.OFFSET_CLOSE if has_same_direction_position else TdApi.OFFSET_OPEN
        except Exception as e:
            logger.error(f"判断开平方向失败: {e}")
            # 出错时默认开仓
            return TdApi.OFFSET_OPEN
    
    # CTP回调函数
    def onFrontConnected(self):
        """前置机连接成功回调"""
        logger.info("CTP前置机连接成功")
        self.connected = True
        
        # 连接成功后进行认证
        try:
            self.api.authenticate(self.broker_id, self.investor_id, self.password)
        except Exception as e:
            logger.error(f"认证失败: {e}")
            self.connect_event.set()
    
    def onRspAuthenticate(self, data, error, reqid, last):
        """认证回调"""
        if error["ErrorID"] != 0:
            logger.error(f"认证失败: {error['ErrorMsg']}")
            self.authenticated = False
            self.connect_event.set()
        else:
            logger.info("CTP认证成功")
            self.authenticated = True
            
            # 认证成功后登录
            try:
                self.api.reqUserLogin({
                    "broker_id": self.broker_id,
                    "user_id": self.investor_id,
                    "password": self.password
                }, 0)
            except Exception as e:
                logger.error(f"登录失败: {e}")
                self.connect_event.set()
    
    def onRspUserLogin(self, data, error, reqid, last):
        """登录回调"""
        if error["ErrorID"] != 0:
            logger.error(f"登录失败: {error['ErrorMsg']}")
            self.login_success = False
        else:
            logger.info("CTP登录成功")
            self.login_success = True
        
        # 无论成功失败，都设置连接事件
        self.connect_event.set()
    
    def onRspOrderInsert(self, data, error, reqid, last):
        """报单录入回调"""
        if error["ErrorID"] != 0:
            logger.error(f"报单失败: {error['ErrorMsg']}")
        else:
            logger.info(f"报单成功: {data['OrderRef']}")
    
    def onRtnOrder(self, data):
        """报单状态回调"""
        order_info = {
            "order_id": data["OrderRef"],
            "symbol": data["InstrumentID"],
            "status": self._convert_ctp_status(data["OrderStatus"]),
            "filled_volume": data["VolumeTraded"],
            "remaining_volume": data["VolumeTotal"],
            "timestamp": datetime.now()
        }
        self._on_order_update(order_info)
    
    def onRtnTrade(self, data):
        """成交回调"""
        trade_info = {
            "order_id": data["OrderRef"],
            "symbol": data["InstrumentID"],
            "trade_volume": data["Volume"],
            "trade_price": data["Price"],
            "timestamp": datetime.now()
        }
        self._on_order_update(trade_info)
    
    def onRspQryOrder(self, data, error, reqid, last):
        """查询订单回调"""
        if error["ErrorID"] != 0:
            logger.error(f"查询订单失败: {error['ErrorMsg']}")
        elif data:
            order_id = data.get("OrderRef")
            self.order_data[order_id] = {
                "order_id": order_id,
                "symbol": data.get("InstrumentID"),
                "status": self._convert_ctp_status(data.get("OrderStatus")),
                "filled_volume": data.get("VolumeTraded"),
                "remaining_volume": data.get("VolumeTotal"),
                "price": data.get("Price")
            }
        
        if last:
            # 最后一条数据，触发事件
            if "order" in self.query_events:
                self.query_events["order"].set()
    
    def onRspQryInvestorPosition(self, data, error, reqid, last):
        """查询持仓回调"""
        if error["ErrorID"] != 0:
            logger.error(f"查询持仓失败: {error['ErrorMsg']}")
        elif data:
            self.position_data.append({
                "symbol": data.get("InstrumentID"),
                "direction": "BUY" if data.get("Direction") == "0" else "SELL",
                "volume": data.get("Position") or 0,
                "available": data.get("Position") - (data.get("Frozen")) or 0,
                "avg_price": data.get("OpenPrice") or 0
            })
        
        if last:
            # 最后一条数据，触发事件
            if "position" in self.query_events:
                self.query_events["position"].set()
    
    def onRspQryTradingAccount(self, data, error, reqid, last):
        """查询账户回调"""
        if error["ErrorID"] != 0:
            logger.error(f"查询账户失败: {error['ErrorMsg']}")
        elif data:
            self.account_data = {
                "total_asset": data.get("TotalAsset") or 0,
                "cash": data.get("Available") or 0,
                "frozen_cash": data.get("FrozenMargin") or 0
            }
        
        if last:
            # 最后一条数据，触发事件
            if "account" in self.query_events:
                self.query_events["account"].set()
    
    def _convert_ctp_status(self, status: str) -> str:
        """转换CTP订单状态"""
        status_map = {
            "0": "filled",        # 全部成交
            "1": "partial_filled",  # 部分成交
            "2": "partial_filled",  # 部分成交还在队列中
            "3": "pending",       # 未成交还在队列中
            "4": "cancelled",    # 未成交不在队列中
            "5": "cancelled"     # 撤单
        }
        return status_map.get(status, "unknown")


class BrokerAdapterFactory:
    """券商适配器工厂"""
    
    @staticmethod
    def create_adapter(broker_type: str, config: Dict) -> BrokerAdapter:
        """创建适配器"""
        if broker_type == "qmt":
            return QMTAdapter(config)
        elif broker_type == "ctp":
            return CTPAdapter(config)
        else:
            raise ValueError(f"不支持的券商类型: {broker_type}")


# ==================== 与现有交易系统集成 ====================

class TradeExecutorWithBroker:
    """支持券商对接的交易执行器"""
    
    def __init__(self, broker_adapter: BrokerAdapter):
        self.broker = broker_adapter
        self.pending_orders = {}  # 待处理订单
        
        # 设置订单回调
        self.broker.set_order_callback(self._on_broker_order_update)
    
    def connect(self) -> bool:
        """连接券商"""
        return self.broker.connect()
    
    def disconnect(self) -> bool:
        """断开券商连接"""
        return self.broker.disconnect()
    
    def execute_trade(self, signal: Dict) -> Dict:
        """执行交易"""
        # 发送订单到券商
        result = self.broker.send_order(
            symbol=signal["symbol"],
            direction=signal["direction"],
            price=signal["entry_price"],
            volume=signal["position_size"]
        )
        
        if result["status"] == "submitted":
            # 保存订单信息
            self.pending_orders[result["order_id"]] = {
                "signal": signal,
                "order_id": result["order_id"],
                "status": "submitted"
            }
        
        return result
    
    def _on_broker_order_update(self, order_info: Dict):
        """处理券商订单状态更新"""
        order_id = order_info.get("order_id")
        
        if order_id in self.pending_orders:
            # 更新订单状态
            self.pending_orders[order_id]["status"] = order_info.get("status")
            self.pending_orders[order_id]["filled_volume"] = order_info.get("filled_volume", 0)
            self.pending_orders[order_id]["filled_price"] = order_info.get("filled_price", 0)
            
            # 如果订单完成，从待处理列表中移除
            if order_info.get("status") in ["filled", "cancelled"]:
                del self.pending_orders[order_id]
    
    def query_position(self, symbol: Optional[str] = None) -> List[Dict]:
        """查询持仓"""
        return self.broker.query_position(symbol)
    
    def query_account(self) -> Dict:
        """查询账户"""
        return self.broker.query_account()


# ==================== 使用示例 ====================

def example():
    """使用示例"""
    
    # 1. 股票交易示例（QMT）
    qmt_config = {
        "account_id": "12345678",
        "path": "D:\\QMT"
    }
    
    qmt_adapter = BrokerAdapterFactory.create_adapter("qmt", qmt_config)
    
    # 连接
    if qmt_adapter.connect():
        print("QMT连接成功")
        
        # 发送订单
        result = qmt_adapter.send_order(
            symbol="600000.SH",
            direction="BUY",
            price=10.5,
            volume=1000
        )
        print(f"订单结果: {result}")
        
        # 查询持仓
        positions = qmt_adapter.query_position()
        print(f"持仓: {positions}")
        
        # 查询账户
        account = qmt_adapter.query_account()
        print(f"账户: {account}")
        
        # 断开连接
        qmt_adapter.disconnect()
    
    # 2. 期货交易示例（CTP）
    ctp_config = {
        "broker_id": "9999",
        "investor_id": "123456",
        "password": "your_password",
        "front_address": "tcp://180.168.146.187:10101"
    }
    
    ctp_adapter = BrokerAdapterFactory.create_adapter("ctp", ctp_config)
    
    # 连接
    if ctp_adapter.connect():
        print("CTP连接成功")
        
        # 发送订单
        result = ctp_adapter.send_order(
            symbol="rb2505",
            direction="BUY",
            price=3500,
            volume=1
        )
        print(f"订单结果: {result}")
        
        # 断开连接
        ctp_adapter.disconnect()


if __name__ == "__main__":
    example()
