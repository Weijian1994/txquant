
import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Dict, Any, Optional

# 尝试导入MinuteRiskManager，如果失败则使用RiskManager
try:
    from strategy.minute_strategy import MinuteRiskManager as RiskManager
except ImportError:
    from strategy.dual_ma_strategy import RiskManager

class BacktestSystem:
    """历史数据回测系统框架"""
    
    def __init__(self, initial_capital: float = 100000.0, 
                 commission_rate: float = 0.0003, 
                 slippage_pct: float = 0.0001):
        """
        :param initial_capital: 初始资金
        :param commission_rate: 手续费率 (0.0003 为 0.03%)
        :param slippage_pct: 滑点比例 (0.0001 为 0.01%)
        """
        self.initial_capital = initial_capital
        self.commission_rate = commission_rate
        self.slippage_pct = slippage_pct
        
    def calculate_metrics(self, equity_curve: pd.Series, risk_free_rate: float = 0.02) -> Dict[str, Any]:
        """
        计算绩效评估指标
        :param equity_curve: 权益曲线 (每日总资产)
        :param risk_free_rate: 无风险利率
        :return: 绩效指标字典
        """
        if len(equity_curve) < 2:
            return {}
            
        # 收益率计算
        total_return = (equity_curve.iloc[-1] / equity_curve.iloc[0]) - 1
        daily_returns = equity_curve.pct_change().dropna()
        
        # 年化收益率 (假设一年252个交易日)
        annual_return = (1 + total_return) ** (252 / len(equity_curve)) - 1
        
        # 波动率
        volatility = daily_returns.std() * np.sqrt(252)
        
        # 夏普比率 (Sharpe Ratio)
        excess_returns = annual_return - risk_free_rate
        sharpe_ratio = excess_returns / volatility if volatility != 0 else 0
        
        # 最大回撤 (Maximum Drawdown)
        drawdown = (equity_curve - equity_curve.cummax()) / equity_curve.cummax()
        max_drawdown = drawdown.min()
        
        # 胜率计算 (简化的交易统计逻辑)
        # 这里需要更复杂的交易对分析来计算真正的胜率，
        # 在回测主逻辑中计算更好。
        
        return {
            'total_return': total_return,
            'annual_return': annual_return,
            'volatility': volatility,
            'sharpe_ratio': sharpe_ratio,
            'max_drawdown': max_drawdown,
            'final_equity': equity_curve.iloc[-1]
        }
    
    def run_backtest(self, df: pd.DataFrame, strategy: Any, symbol: str) -> Dict[str, Any]:
        """
        运行回测
        :param df: 历史数据
        :param strategy: 策略实例
        :param symbol: 交易代码
        :return: 回测结果报告
        """
        # 设置数据索引
        if 'datetime' in df.columns:
            df = df.set_index('datetime')
        
        # 获取策略信号
        signals = strategy.generate_signals(df, symbol)
        
        # 初始化账户状态
        capital = self.initial_capital
        position = 0  # 当前仓位 (手数)
        equity = [capital]
        trades = []
        
        current_pos_info = None  # {'entry_price': float, 'direction': str, 'size': float}
        
        # 逐日模拟交易逻辑
        # 为了演示，我们使用简化的回测循环
        signal_map = {s.timestamp: s for s in signals}
        
        for i in range(1, len(df)):
            current_date = df.index[i]
            current_price = df.iloc[i]['close']
            
            # 1. 检查当前持仓是否触发止损止盈
            if current_pos_info:
                exit_reason = RiskManager.check_exit(
                    current_pos_info, current_price, 
                    strategy.stop_loss_pct, strategy.take_profit_pct
                )
                if exit_reason:
                    # 平仓
                    exit_price = current_price * (1 - self.slippage_pct if current_pos_info['direction'] == 'BUY' else 1 + self.slippage_pct)
                    commission = exit_price * current_pos_info['size'] * self.commission_rate
                    
                    pnl = (exit_price - current_pos_info['entry_price']) * current_pos_info['size'] if current_pos_info['direction'] == 'BUY' else (current_pos_info['entry_price'] - exit_price) * current_pos_info['size']
                    capital += pnl - commission
                    
                    trades.append({
                        'exit_time': current_date,
                        'exit_price': exit_price,
                        'pnl': pnl - commission,
                        'reason': exit_reason
                    })
                    current_pos_info = None
                    position = 0
            
            # 2. 检查是否有新的策略信号
            if current_date in signal_map and not current_pos_info:
                signal = signal_map[current_date]
                
                # 开仓
                entry_price = signal.price * (1 + self.slippage_pct if signal.direction == 'BUY' else 1 - self.slippage_pct)
                # 仓位控制：使用 50% 的资金
                trade_capital = capital * 0.5
                size = trade_capital / entry_price
                commission = entry_price * size * self.commission_rate
                
                capital -= commission
                current_pos_info = {
                    'entry_time': current_date,
                    'entry_price': entry_price,
                    'direction': signal.direction,
                    'size': size
                }
                position = size if signal.direction == 'BUY' else -size
                
            # 更新当日权益
            current_equity = capital
            if current_pos_info:
                pnl = (current_price - current_pos_info['entry_price']) * current_pos_info['size'] if current_pos_info['direction'] == 'BUY' else (current_pos_info['entry_price'] - current_price) * current_pos_info['size']
                current_equity += pnl
            
            equity.append(current_equity)
            
        equity_series = pd.Series(equity, index=df.index)
        metrics = self.calculate_metrics(equity_series)
        
        return {
            'metrics': metrics,
            'equity_curve': equity_series,
            'trades': trades
        }
