
import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Dict, Optional, Tuple, Any
from strategy.base_strategy import BaseStrategy, TradingSignal

class DualMAStrategy(BaseStrategy):
    """双均线交叉策略实现"""
    
    def __init__(self, fast_period: int = 5, slow_period: int = 20, 
                 stop_loss_pct: float = 0.02, take_profit_pct: float = 0.05):
        """
        初始化双均线策略
        :param fast_period: 快线周期 (如 5日均线)
        :param slow_period: 慢线周期 (如 20日均线)
        :param stop_loss_pct: 止损比例 (0.02 表示 2%)
        :param take_profit_pct: 止盈比例 (0.05 表示 5%)
        """
        self.fast_period = fast_period
        self.slow_period = slow_period
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        
    def generate_signals(self, df: pd.DataFrame, symbol: str) -> List[TradingSignal]:
        """
        生成交易信号逻辑
        :param df: 包含 OHLCV 的 DataFrame
        :param symbol: 交易代码
        :return: 信号列表
        """
        if len(df) < self.slow_period + 1:
            return []
        
        # 计算快慢均线
        df = df.copy()
        df['fast_ma'] = df['close'].rolling(window=self.fast_period).mean()
        df['slow_ma'] = df['close'].rolling(window=self.slow_period).mean()
        
        signals = []
        
        # 信号逻辑：金叉买入，死叉卖出
        last_idx = len(df) - 1
        current_row = df.iloc[last_idx]
        prev_row = df.iloc[last_idx - 1]
        
        # 诊断日志：显示当前均线状态
        diff = current_row['fast_ma'] - current_row['slow_ma']
        status = "BULLISH" if diff > 0 else "BEARISH"
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Strategy Diagnostic: {symbol} | 快线:{current_row['fast_ma']:.2f} | 慢线:{current_row['slow_ma']:.2f} | 差值:{diff:.2f} ({status})")

        for i in range(self.slow_period, len(df)):
            current_row = df.iloc[i]
            prev_row = df.iloc[i-1]
            
            # 金叉：快线上穿慢线
            if prev_row['fast_ma'] <= prev_row['slow_ma'] and current_row['fast_ma'] > current_row['slow_ma']:
                signals.append(TradingSignal(
                    symbol=symbol,
                    direction='BUY',
                    price=current_row['close'],
                    timestamp=current_row.name if isinstance(current_row.name, datetime) else datetime.now(),
                    reason=f"Golden Cross: {self.fast_period}MA > {self.slow_period}MA"
                ))
            
            # 死叉：快线下穿慢线
            elif prev_row['fast_ma'] >= prev_row['slow_ma'] and current_row['fast_ma'] < current_row['slow_ma']:
                signals.append(TradingSignal(
                    symbol=symbol,
                    direction='SELL',
                    price=current_row['close'],
                    timestamp=current_row.name if isinstance(current_row.name, datetime) else datetime.now(),
                    reason=f"Death Cross: {self.fast_period}MA < {self.slow_period}MA"
                ))
                
        return signals

    def optimize_params(self, df: pd.DataFrame, **kwargs) -> Dict[str, Any]:
        """
        简单参数优化逻辑 (Grid Search)
        :return: {'fast_period': int, 'slow_period': int, 'best_return': float}
        """
        fast_range = kwargs.get('fast_range', range(2, 10))
        slow_range = kwargs.get('slow_range', range(10, 30))
        
        best_return = -np.inf
        best_params = (self.fast_period, self.slow_period)
        
        for f in fast_range:
            for s in slow_range:
                if f >= s: continue
                
                # 简化收益率计算用于优化
                temp_df = df.copy()
                temp_df['f_ma'] = temp_df['close'].rolling(f).mean()
                temp_df['s_ma'] = temp_df['close'].rolling(s).mean()
                temp_df['signal'] = np.where(temp_df['f_ma'] > temp_df['s_ma'], 1, 0)
                temp_df['returns'] = temp_df['close'].pct_change()
                temp_df['strat_returns'] = temp_df['signal'].shift(1) * temp_df['returns']
                
                total_return = (1 + temp_df['strat_returns']).prod() - 1
                if total_return > best_return:
                    best_return = total_return
                    best_params = (f, s)
                    
        return {
            'fast_period': best_params[0],
            'slow_period': best_params[1],
            'best_return': best_return
        }

class RiskManager:
    """风险控制机制"""
    
    @staticmethod
    def check_exit(position: Dict, current_price: float, stop_loss_pct: float, take_profit_pct: float) -> Optional[str]:
        """
        检查是否触发止损或止盈
        :param position: 持仓信息 {'entry_price': float, 'direction': str}
        :param current_price: 当前价格
        :return: 触发原因或 None
        """
        entry_price = position['entry_price']
        direction = position['direction']
        
        if direction == 'BUY':
            # 止损
            if current_price <= entry_price * (1 - stop_loss_pct):
                return "Stop Loss"
            # 止盈
            if current_price >= entry_price * (1 + take_profit_pct):
                return "Take Profit"
        elif direction == 'SELL':
            # 止损
            if current_price >= entry_price * (1 + stop_loss_pct):
                return "Stop Loss"
            # 止盈
            if current_price <= entry_price * (1 - take_profit_pct):
                return "Take Profit"
                
        return None
