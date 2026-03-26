
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import time
import logging

# 尝试导入后端风控管理器以增强合规性
try:
    from backend.engine.risk_manager import get_risk_manager
    HAS_BACKEND_RISK = True
except ImportError:
    HAS_BACKEND_RISK = False

logger = logging.getLogger(__name__)

class Order:
    """订单对象"""
    def __init__(self, symbol: str, direction: str, price: float, size: float, 
                 offset: str = 'OPEN', order_type: str = 'MARKET', timestamp: datetime = None):
        self.symbol = symbol
        self.direction = direction  # 'BUY' or 'SELL'
        self.offset = offset        # 'OPEN' or 'CLOSE'
        self.price = price
        self.size = size
        self.order_type = order_type
        self.timestamp = timestamp or datetime.now()
        self.status = 'PENDING'
        self.filled_price = 0.0
        self.filled_time = None

class SimulatedBroker:
    """模拟交易执行器（撮合引擎）"""
    
    def __init__(self, initial_capital: float = 100000.0, 
                 commission_rate: float = 0.0003, 
                 slippage_pct: float = 0.0001):
        self.initial_capital = initial_capital
        self.capital = initial_capital
        self.commission_rate = commission_rate
        self.slippage_pct = slippage_pct
        
        # 针对中国市场的品种配置
        self.multipliers = {
            'rb': 10, 'cu': 5, 'al': 5, 'zn': 5, 'au': 1000, 'ag': 15, # 期货乘数
            'default_future': 10,
            'stock': 1 # 股票乘数为 1
        }
        self.margin_rates = {
            'default_future': 0.1, # 期货 10% 保证金
            'stock': 1.0           # 股票 100% 保证金
        }
        
        self.positions = {}  # {symbol: {'size': float, 'entry_price': float, 'direction': str, 'margin': float}}
        self.orders = []
        self.trade_history = []

    def _get_contract_info(self, symbol: str) -> Dict[str, Any]:
        """获取合约信息 (乘数, 保证金率, 是否为股票)"""
        is_stock = False
        if len(symbol) == 6 and symbol.isdigit():
            is_stock = True
        elif '.' in symbol:
            base_symbol = symbol.split('.')[0]
            if len(base_symbol) == 6 and base_symbol.isdigit():
                is_stock = True
        
        if is_stock:
            return {'multiplier': 1, 'margin_rate': 1.0, 'is_stock': True}
        
        # 期货处理
        import re
        match = re.match(r'^([a-zA-Z]+)', symbol.split('.')[-1] if '.' in symbol else symbol)
        prefix = match.group(1).lower() if match else ''
        
        multiplier = self.multipliers.get(prefix, self.multipliers['default_future'])
        margin_rate = self.margin_rates.get(prefix, self.margin_rates['default_future'])
        
        return {'multiplier': multiplier, 'margin_rate': margin_rate, 'is_stock': False}
        
    def submit_order(self, order: Order, current_market_price: float, risk_config: Optional[Dict] = None) -> Dict[str, Any]:
        """
        提交并尝试撮合订单 (支持期货多空、保证金、乘数)
        """
        contract_info = self._get_contract_info(order.symbol)
        multiplier = contract_info['multiplier']
        margin_rate = contract_info['margin_rate']
        is_stock = contract_info['is_stock']

        # 1. 合规性检查 (Risk Management)
        if HAS_BACKEND_RISK:
            risk_manager = get_risk_manager()
            from dataclasses import dataclass
            @dataclass
            class MockAccount:
                today_pnl: float = 0.0
                total_asset: float = self.capital
            
            @dataclass
            class MockPosition:
                volume: float = self.positions.get(order.symbol, {}).get('size', 0)
            
            final_risk_config = risk_config or {
                'max_position_stock': 10000, 
                'max_position_future': 100, 
                'daily_loss_limit': 10000
            }
            
            if order.offset == 'OPEN':
                passed = risk_manager.check_all(
                    account=MockAccount(),
                    position=MockPosition(),
                    symbol=order.symbol,
                    volume=order.size,
                    risk_config=final_risk_config
                )
                if not passed:
                    order.status = 'REJECTED'
                    reason = "Risk Management Rejected: Position or Loss Limit Exceeded"
                    return {"status": "rejected", "order": order, "reason": reason}

        order.status = 'SUBMITTED'
        
        from app.services.trading_rules import TradingRules
        
        # 2. 计算撮合价格 (考虑滑点)
        if order.order_type == 'MARKET':
            # 使用 TradingRules 计算成交滑点
            slippage = TradingRules.get_slippage(order.symbol, current_market_price)
            filled_price = current_market_price + slippage if order.direction == 'BUY' else current_market_price - slippage
        else: # LIMIT ORDER
            if order.direction == 'BUY' and current_market_price <= order.price:
                filled_price = order.price
            elif order.direction == 'SELL' and current_market_price >= order.price:
                filled_price = order.price
            else:
                order.status = 'PENDING'
                self.orders.append(order)
                return {"status": "pending", "order": order}
        
        # 3. 计算手续费 (使用 TradingRules 统一逻辑)
        is_open = order.offset == 'OPEN'
        commission = TradingRules.calculate_fee(order.symbol, order.size, filled_price, is_open=is_open, is_today=True)
        
        # 计算成交金额 (统一使用 TradingRules 获取乘数)
        multiplier = TradingRules.get_multiplier(order.symbol)
        notional_value = filled_price * order.size * multiplier
        
        # 4. 更新持仓和资金 (支持 OPEN/CLOSE)
        pnl = 0
        if order.offset == 'OPEN':
            margin_required = notional_value * margin_rate
            if self.capital < margin_required + commission:
                order.status = 'REJECTED'
                return {"status": "rejected", "order": order, "reason": "Insufficient Margin"}
            
            self.capital -= commission # 开仓先扣手续费
            # 记录持仓
            pos_key = f"{order.symbol}_{order.direction}"
            if pos_key not in self.positions:
                self.positions[pos_key] = {
                    'symbol': order.symbol,
                    'size': order.size,
                    'entry_price': filled_price,
                    'direction': order.direction,
                    'margin': margin_required,
                    'entry_date': datetime.now().date(),
                    'multiplier': multiplier
                }
            else:
                # 增仓
                pos = self.positions[pos_key]
                new_size = pos['size'] + order.size
                pos['entry_price'] = (pos['entry_price'] * pos['size'] + filled_price * order.size) / new_size
                pos['size'] = new_size
                pos['margin'] += margin_required

        elif order.offset == 'CLOSE':
            # 找到对应的持仓 (买入开仓对应卖出平仓，卖出开仓对应买入平仓)
            opposite_direction = 'SELL' if order.direction == 'BUY' else 'BUY'
            pos_key = f"{order.symbol}_{opposite_direction}"
            
            if pos_key not in self.positions:
                order.status = 'REJECTED'
                return {"status": "rejected", "order": order, "reason": "No Position to Close"}
            
            pos = self.positions[pos_key]
            
            # A股 T+1 规则检查
            if is_stock and pos['entry_date'] >= datetime.now().date():
                order.status = 'REJECTED'
                return {"status": "rejected", "order": order, "reason": "T+1 Rule Violation"}

            # 平仓盈亏计算
            if opposite_direction == 'BUY': # 平多头
                pnl = (filled_price - pos['entry_price']) * order.size * multiplier
            else: # 平空头
                pnl = (pos['entry_price'] - filled_price) * order.size * multiplier
            
            # 释放保证金并结算盈亏
            released_margin = (pos['margin'] / pos['size']) * order.size
            self.capital += (released_margin + pnl - commission)
            
            self.trade_history.append({
                'symbol': order.symbol,
                'direction': order.direction,
                'entry_price': pos['entry_price'],
                'exit_price': filled_price,
                'size': order.size,
                'pnl': pnl - commission,
                'timestamp': datetime.now()
            })
            
            if order.size >= pos['size']:
                del self.positions[pos_key]
            else:
                pos['size'] -= order.size
                pos['margin'] -= released_margin

        order.status = 'FILLED'
        order.filled_price = filled_price
        order.filled_time = datetime.now()
        self.orders.append(order)
        
        return {"status": "filled", "order": order, "filled_price": filled_price, "commission": commission, "pnl": pnl - commission if order.offset == 'CLOSE' else 0}

    def get_account_summary(self, current_prices: Dict[str, float]) -> Dict[str, Any]:
        """获取账户摘要 (支持期货权益计算)"""
        unrealized_pnl = 0
        total_margin = 0
        
        for pos_key, pos in self.positions.items():
            symbol = pos['symbol']
            if symbol in current_prices:
                price = current_prices[symbol]
                if pos['direction'] == 'BUY':
                    pnl = (price - pos['entry_price']) * pos['size'] * pos['multiplier']
                else:
                    pnl = (pos['entry_price'] - price) * pos['size'] * pos['multiplier']
                unrealized_pnl += pnl
                total_margin += pos['margin']
                
        # 动态权益 = 余额 + 未实现盈亏
        total_equity = self.capital + unrealized_pnl
        
        return {
            'cash': self.capital,
            'total_equity': total_equity,
            'margin_used': total_margin,
            'available_funds': self.capital - total_margin,
            'positions': self.positions,
            'unrealized_pnl': unrealized_pnl
        }

class RealTimeMarketMock:
    """实时行情模拟器"""
    
    def __init__(self, symbol: str, base_price: float = 3000.0, volatility: float = 0.001):
        self.symbol = symbol
        self.current_price = base_price
        self.volatility = volatility
        self.history = []
        
    def get_next_tick(self) -> float:
        """获取下一跳价格"""
        change = np.random.normal(0, self.volatility)
        self.current_price *= (1 + change)
        self.history.append({'timestamp': datetime.now(), 'price': self.current_price})
        return self.current_price

    def get_history_df(self) -> pd.DataFrame:
        """获取行情历史"""
        df = pd.DataFrame(self.history)
        if not df.empty:
            df.set_index('timestamp', inplace=True)
            df.rename(columns={'price': 'close'}, inplace=True)
            # 补全 OHLC
            df['open'] = df['close']
            df['high'] = df['close'] * 1.001
            df['low'] = df['close'] * 0.999
            df['volume'] = 100
        return df
