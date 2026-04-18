import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Dict, Optional, Any
from strategy.base_strategy import BaseStrategy, TradingSignal

class MarketSelector:
    """市场选择器"""
    
    @staticmethod
    def select_symbols(df_dict: Dict[str, pd.DataFrame], **kwargs) -> List[str]:
        """
        筛选适合一分钟交易的品种
        :param df_dict: 各品种的行情数据
        :param kwargs: 筛选参数
        :return: 筛选后的品种列表
        """
        selected = []
        
        # 默认筛选参数
        min_volume = kwargs.get('min_volume', 100000000)  # 最小日成交量（1亿）
        min_turnover = kwargs.get('min_turnover', 0.01)  # 最小换手率（1%）
        max_atr_ratio = kwargs.get('max_atr_ratio', 0.03)  # 最大ATR比率（3%）
        min_atr_ratio = kwargs.get('min_atr_ratio', 0.005)  # 最小ATR比率（0.5%）
        
        for symbol, df in df_dict.items():
            if len(df) < 20:
                continue
            
            # 计算流动性指标
            avg_volume = df['volume'].mean()
            if avg_volume < min_volume:
                continue
            
            # 计算换手率（简化计算）
            close_price = df['close'].iloc[-1]
            if close_price == 0:
                continue
            avg_turnover = (df['volume'] * df['close']).mean() / (close_price * 1000000)
            if avg_turnover < min_turnover:
                continue
            
            # 计算波动性指标（使用更高效的方法）
            high = df['high'].values
            low = df['low'].values
            close = df['close'].values
            prev_close = np.roll(close, 1)
            prev_close[0] = close[0]  # 处理第一个数据点
            
            tr1 = high - low
            tr2 = np.abs(high - prev_close)
            tr3 = np.abs(low - prev_close)
            tr = np.maximum(tr1, np.maximum(tr2, tr3))
            avg_atr = tr.mean()
            avg_close = close.mean()
            if avg_close == 0:
                continue
            atr_ratio = avg_atr / avg_close
            
            # 筛选条件
            if (atr_ratio >= min_atr_ratio and
                atr_ratio <= max_atr_ratio):
                selected.append(symbol)
        
        return selected

class MinuteStrategy(BaseStrategy):
    """一分钟交易策略"""
    
    def __init__(self, 
                 rsi_period: int = 14, 
                 rsi_overbought: int = 70, 
                 rsi_oversold: int = 30, 
                 macd_fast: int = 12, 
                 macd_slow: int = 26, 
                 macd_signal: int = 9, 
                 stop_loss_pct: float = 0.01, 
                 take_profit_pct: float = 0.015, 
                 target_profit: float = 1.5,
                 commission_rate: float = 0.0003,
                 slippage_pct: float = 0.0001):
        """
        初始化一分钟交易策略
        :param rsi_period: RSI周期
        :param rsi_overbought: RSI超买阈值
        :param rsi_oversold: RSI超卖阈值
        :param macd_fast: MACD快线周期
        :param macd_slow: MACD慢线周期
        :param macd_signal: MACD信号周期
        :param stop_loss_pct: 止损比例
        :param take_profit_pct: 止盈比例
        :param target_profit: 目标盈利（元）
        :param commission_rate: 手续费率
        :param slippage_pct: 滑点比例
        """
        self.rsi_period = rsi_period
        self.rsi_overbought = rsi_overbought
        self.rsi_oversold = rsi_oversold
        self.macd_fast = macd_fast
        self.macd_slow = macd_slow
        self.macd_signal = macd_signal
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.target_profit = target_profit
        self.commission_rate = commission_rate
        self.slippage_pct = slippage_pct
        
    def calculate_rsi(self, prices: pd.Series, period: int) -> pd.Series:
        """计算RSI指标"""
        delta = prices.diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        # 使用ewm代替rolling提高计算效率
        gain = gain.ewm(alpha=1/period, adjust=False).mean()
        loss = loss.ewm(alpha=1/period, adjust=False).mean()
        rs = gain / (loss + 1e-10)  # 避免除零
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def calculate_macd(self, prices: pd.Series, fast: int, slow: int, signal: int) -> Dict[str, pd.Series]:
        """计算MACD指标"""
        # 直接计算，避免中间变量
        exp1 = prices.ewm(span=fast, adjust=False).mean()
        exp2 = prices.ewm(span=slow, adjust=False).mean()
        macd = exp1 - exp2
        signal_line = macd.ewm(span=signal, adjust=False).mean()
        histogram = macd - signal_line
        return {'macd': macd, 'signal': signal_line, 'histogram': histogram}
    
    def generate_signals(self, df: pd.DataFrame, symbol: str) -> List[TradingSignal]:
        """
        生成交易信号
        :param df: 行情数据
        :param symbol: 标的代码
        :return: 信号列表
        """
        min_length = max(self.rsi_period, self.macd_slow + self.macd_signal)
        if len(df) < min_length:
            return []
        
        # 只计算最近需要的数据，避免全量计算
        close_prices = df['close']
        
        # 计算RSI
        rsi = self.calculate_rsi(close_prices, self.rsi_period)
        
        # 计算MACD
        macd_result = self.calculate_macd(close_prices, self.macd_fast, self.macd_slow, self.macd_signal)
        macd = macd_result['macd']
        macd_signal = macd_result['signal']
        
        signals = []
        
        # 生成所有信号
        for i in range(1, len(df)):
            current_rsi = rsi.iloc[i]
            prev_rsi = rsi.iloc[i - 1]
            current_macd = macd.iloc[i]
            prev_macd = macd.iloc[i - 1]
            current_macd_signal = macd_signal.iloc[i]
            prev_macd_signal = macd_signal.iloc[i - 1]
            current_close = close_prices.iloc[i]
            current_timestamp = df.index[i] if isinstance(df.index[i], datetime) else datetime.now()
            
            # 买入信号：RSI超卖 + MACD金叉
            if (current_rsi < self.rsi_oversold and
                prev_macd <= prev_macd_signal and
                current_macd > current_macd_signal):
                signals.append(TradingSignal(
                    symbol=symbol,
                    direction='BUY',
                    price=current_close,
                    timestamp=current_timestamp,
                    reason=f"RSI Oversold + MACD Golden Cross"
                ))
            
            # 卖出信号：RSI超买 + MACD死叉
            elif (current_rsi > self.rsi_overbought and
                  prev_macd >= prev_macd_signal and
                  current_macd < current_macd_signal):
                signals.append(TradingSignal(
                    symbol=symbol,
                    direction='SELL',
                    price=current_close,
                    timestamp=current_timestamp,
                    reason=f"RSI Overbought + MACD Death Cross"
                ))
        
        return signals
    
    def calculate_trading_cost(self, price: float, quantity: int) -> float:
        """
        计算交易成本
        :param price: 交易价格
        :param quantity: 交易数量
        :return: 交易成本（元）
        """
        # 滑点成本
        slippage_cost = price * quantity * self.slippage_pct
        # 手续费
        commission_cost = price * quantity * self.commission_rate
        # 最小手续费（如果有）
        min_commission = 5.0
        commission_cost = max(commission_cost, min_commission)
        return slippage_cost + commission_cost
    
    def calculate_profit_with_cost(self, entry_price: float, exit_price: float, quantity: int, direction: str) -> float:
        """
        计算考虑交易成本后的实际盈利
        :param entry_price: 入场价格
        :param exit_price: 出场价格
        :param quantity: 交易数量
        :param direction: 交易方向
        :return: 实际盈利（元）
        """
        # 计算毛利润
        if direction == 'BUY':
            gross_profit = (exit_price - entry_price) * quantity
        else:  # SELL
            gross_profit = (entry_price - exit_price) * quantity
        
        # 计算交易成本（入场和出场）
        entry_cost = self.calculate_trading_cost(entry_price, quantity)
        exit_cost = self.calculate_trading_cost(exit_price, quantity)
        total_cost = entry_cost + exit_cost
        
        # 实际盈利
        net_profit = gross_profit - total_cost
        return net_profit
    
    def analyze_market_conditions(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        分析不同市场条件下策略的表现
        :param df: 行情数据
        :return: 不同市场条件下的表现分析
        """
        # 计算波动率
        df['volatility'] = df['close'].pct_change().rolling(window=20).std() * np.sqrt(240)
        
        # 分类波动率
        df['volatility_category'] = pd.cut(df['volatility'], 
                                          bins=[0, 0.01, 0.02, 0.03, float('inf')], 
                                          labels=['low', 'medium', 'high', 'very_high'])
        
        # 分类交易时段
        if isinstance(df.index, pd.DatetimeIndex):
            df['hour'] = df.index.hour
            df['time_period'] = pd.cut(df['hour'], 
                                      bins=[0, 10, 11, 14, 15, 24], 
                                      labels=['morning', 'mid_morning', 'afternoon', 'closing', 'night'])
        else:
            df['time_period'] = 'unknown'
        
        # 计算指标
        df['rsi'] = self.calculate_rsi(df['close'], self.rsi_period)
        macd_result = self.calculate_macd(df['close'], self.macd_fast, self.macd_slow, self.macd_signal)
        df['macd'] = macd_result['macd']
        df['macd_signal'] = macd_result['signal']
        
        # 生成信号
        df['signal'] = 0
        df.loc[(df['rsi'] < self.rsi_oversold) & 
               (df['macd'] > df['macd_signal']), 'signal'] = 1
        df.loc[(df['rsi'] > self.rsi_overbought) & 
               (df['macd'] < df['macd_signal']), 'signal'] = -1
        
        # 计算策略收益
        df['returns'] = df['close'].pct_change()
        df['strat_returns'] = df['signal'].shift(1) * df['returns']
        
        # 分析不同波动率下的表现
        volatility_analysis = {}
        for cat in df['volatility_category'].unique():
            if pd.isna(cat):
                continue
            subset = df[df['volatility_category'] == cat]
            if len(subset) > 0:
                volatility_analysis[str(cat)] = {
                    'total_return': (1 + subset['strat_returns']).prod() - 1,
                    'sharpe_ratio': subset['strat_returns'].mean() / (subset['strat_returns'].std() + 1e-10) * np.sqrt(252 * 240),
                    'win_rate': (subset['strat_returns'] > 0).mean(),
                    'avg_profit': subset[subset['strat_returns'] > 0]['strat_returns'].mean(),
                    'avg_loss': subset[subset['strat_returns'] < 0]['strat_returns'].mean(),
                    'trades': len(subset[subset['signal'] != 0])
                }
        
        # 分析不同交易时段下的表现
        time_analysis = {}
        for period in df['time_period'].unique():
            if pd.isna(period):
                continue
            subset = df[df['time_period'] == period]
            if len(subset) > 0:
                time_analysis[str(period)] = {
                    'total_return': (1 + subset['strat_returns']).prod() - 1,
                    'sharpe_ratio': subset['strat_returns'].mean() / (subset['strat_returns'].std() + 1e-10) * np.sqrt(252 * 240),
                    'win_rate': (subset['strat_returns'] > 0).mean(),
                    'avg_profit': subset[subset['strat_returns'] > 0]['strat_returns'].mean(),
                    'avg_loss': subset[subset['strat_returns'] < 0]['strat_returns'].mean(),
                    'trades': len(subset[subset['signal'] != 0])
                }
        
        return {
            'volatility_analysis': volatility_analysis,
            'time_analysis': time_analysis
        }
    
    def optimize_params(self, df: pd.DataFrame, **kwargs) -> Dict[str, Any]:
        """
        参数优化
        :param df: 训练数据
        :return: 最优参数字典
        """
        # 简化的参数优化逻辑
        best_score = -np.inf
        best_params = {}
        
        # 测试不同的RSI参数
        for rsi_period in [10, 14, 20]:
            for rsi_overbought in [65, 70, 75]:
                for rsi_oversold in [25, 30, 35]:
                    # 计算指标
                    temp_df = df.copy()
                    temp_df['rsi'] = self.calculate_rsi(temp_df['close'], rsi_period)
                    macd_result = self.calculate_macd(temp_df['close'], self.macd_fast, self.macd_slow, self.macd_signal)
                    temp_df['macd'] = macd_result['macd']
                    temp_df['macd_signal'] = macd_result['signal']
                    
                    # 生成信号
                    temp_df['signal'] = 0
                    temp_df.loc[(temp_df['rsi'] < rsi_oversold) & 
                               (temp_df['macd'] > temp_df['macd_signal']), 'signal'] = 1
                    temp_df.loc[(temp_df['rsi'] > rsi_overbought) & 
                               (temp_df['macd'] < temp_df['macd_signal']), 'signal'] = -1
                    
                    # 计算策略收益
                    temp_df['returns'] = temp_df['close'].pct_change()
                    temp_df['strat_returns'] = temp_df['signal'].shift(1) * temp_df['returns']
                    total_return = (1 + temp_df['strat_returns']).prod() - 1
                    
                    # 计算夏普比率（简化）
                    sharpe_ratio = temp_df['strat_returns'].mean() / (temp_df['strat_returns'].std() + 1e-10) * np.sqrt(252 * 240)
                    
                    # 综合评分
                    score = total_return * 0.7 + sharpe_ratio * 0.3
                    
                    if score > best_score:
                        best_score = score
                        best_params = {
                            'rsi_period': rsi_period,
                            'rsi_overbought': rsi_overbought,
                            'rsi_oversold': rsi_oversold,
                            'total_return': total_return,
                            'sharpe_ratio': sharpe_ratio
                        }
        
        return best_params
    
    def adapt_params(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        自适应调整策略参数
        :param df: 最近的市场数据
        :return: 调整后的参数字典
        """
        # 计算市场波动率
        volatility = df['close'].pct_change().rolling(window=20).std().iloc[-1] * np.sqrt(240)
        
        # 计算趋势强度
        df['ma5'] = df['close'].rolling(window=5).mean()
        df['ma20'] = df['close'].rolling(window=20).mean()
        trend_strength = (df['ma5'].iloc[-1] - df['ma20'].iloc[-1]) / df['ma20'].iloc[-1]
        
        # 根据波动率和趋势强度调整参数
        adjusted_params = {
            'rsi_period': self.rsi_period,
            'rsi_overbought': self.rsi_overbought,
            'rsi_oversold': self.rsi_oversold,
            'stop_loss_pct': self.stop_loss_pct,
            'take_profit_pct': self.take_profit_pct
        }
        
        # 高波动率市场
        if volatility > 0.02:
            adjusted_params['rsi_period'] = min(self.rsi_period + 2, 20)  # 增加RSI周期
            adjusted_params['stop_loss_pct'] = max(self.stop_loss_pct * 0.8, 0.005)  # 减小止损
            adjusted_params['take_profit_pct'] = min(self.take_profit_pct * 1.2, 0.03)  # 增加止盈
        # 低波动率市场
        elif volatility < 0.01:
            adjusted_params['rsi_period'] = max(self.rsi_period - 2, 10)  # 减小RSI周期
            adjusted_params['stop_loss_pct'] = min(self.stop_loss_pct * 1.2, 0.02)  # 增加止损
            adjusted_params['take_profit_pct'] = max(self.take_profit_pct * 0.8, 0.01)  # 减小止盈
        
        # 强趋势市场
        if abs(trend_strength) > 0.01:
            adjusted_params['rsi_overbought'] = min(self.rsi_overbought + 5, 80)  # 增加超买阈值
            adjusted_params['rsi_oversold'] = max(self.rsi_oversold - 5, 20)  # 减小超卖阈值
        # 震荡市场
        else:
            adjusted_params['rsi_overbought'] = max(self.rsi_overbought - 5, 65)  # 减小超买阈值
            adjusted_params['rsi_oversold'] = min(self.rsi_oversold + 5, 35)  # 增加超卖阈值
        
        return adjusted_params

class StrategyMonitor:
    """策略监控和预警系统"""
    
    def __init__(self, 
                 max_drawdown_threshold: float = 0.05,  # 最大回撤阈值
                 max_consecutive_losses: int = 3,  # 最大连续亏损次数
                 min_win_rate: float = 0.4,  # 最小胜率
                 min_sharpe_ratio: float = 0.5):  # 最小夏普比率
        """
        初始化策略监控器
        :param max_drawdown_threshold: 最大回撤阈值
        :param max_consecutive_losses: 最大连续亏损次数
        :param min_win_rate: 最小胜率
        :param min_sharpe_ratio: 最小夏普比率
        """
        self.max_drawdown_threshold = max_drawdown_threshold
        self.max_consecutive_losses = max_consecutive_losses
        self.min_win_rate = min_win_rate
        self.min_sharpe_ratio = min_sharpe_ratio
        self.trades = []
        self.equity_curve = []
        self.consecutive_losses = 0
    
    def add_trade(self, trade: Dict):
        """
        添加交易记录
        :param trade: 交易记录
        """
        self.trades.append(trade)
        if trade['pnl'] < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0
    
    def update_equity(self, equity: float):
        """
        更新权益曲线
        :param equity: 当前权益
        """
        self.equity_curve.append(equity)
    
    def check_alarms(self) -> List[str]:
        """
        检查预警条件
        :return: 预警信息列表
        """
        alarms = []
        
        # 检查连续亏损
        if self.consecutive_losses >= self.max_consecutive_losses:
            alarms.append(f"连续亏损 {self.consecutive_losses} 次，达到预警阈值")
        
        # 检查最大回撤
        if len(self.equity_curve) > 1:
            peak = max(self.equity_curve)
            current = self.equity_curve[-1]
            drawdown = (peak - current) / peak
            if drawdown >= self.max_drawdown_threshold:
                alarms.append(f"最大回撤 {drawdown:.2%}，达到预警阈值")
        
        # 检查胜率
        if len(self.trades) >= 10:
            win_trades = sum(1 for t in self.trades if t['pnl'] > 0)
            win_rate = win_trades / len(self.trades)
            if win_rate < self.min_win_rate:
                alarms.append(f"胜率 {win_rate:.2%}，低于预警阈值")
        
        # 检查夏普比率
        if len(self.trades) >= 20:
            returns = [t['pnl'] / 100000 for t in self.trades]  # 假设初始资金10万
            sharpe_ratio = np.mean(returns) / (np.std(returns) + 1e-10) * np.sqrt(252 * 240)
            if sharpe_ratio < self.min_sharpe_ratio:
                alarms.append(f"夏普比率 {sharpe_ratio:.2f}，低于预警阈值")
        
        return alarms
    
    def get_performance_stats(self) -> Dict[str, Any]:
        """
        获取策略性能统计
        :return: 性能统计字典
        """
        if not self.trades:
            return {}
        
        win_trades = sum(1 for t in self.trades if t['pnl'] > 0)
        win_rate = win_trades / len(self.trades)
        
        profits = [t['pnl'] for t in self.trades if t['pnl'] > 0]
        losses = [abs(t['pnl']) for t in self.trades if t['pnl'] < 0]
        avg_profit = np.mean(profits) if profits else 0
        avg_loss = np.mean(losses) if losses else 0
        profit_factor = avg_profit / avg_loss if avg_loss > 0 else float('inf')
        
        total_pnl = sum(t['pnl'] for t in self.trades)
        
        if len(self.equity_curve) > 1:
            peak = max(self.equity_curve)
            current = self.equity_curve[-1]
            max_drawdown = (peak - current) / peak
        else:
            max_drawdown = 0
        
        return {
            'total_trades': len(self.trades),
            'win_rate': win_rate,
            'avg_profit': avg_profit,
            'avg_loss': avg_loss,
            'profit_factor': profit_factor,
            'total_pnl': total_pnl,
            'max_drawdown': max_drawdown,
            'consecutive_losses': self.consecutive_losses
        }

class MinuteRiskManager:
    """一分钟交易风险管理器"""
    
    @staticmethod
    def check_exit(position: Dict, current_price: float, stop_loss_pct: float, take_profit_pct: float) -> Optional[str]:
        """
        检查是否触发止损或止盈
        :param position: 持仓信息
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
    
    @staticmethod
    def calculate_position_size(capital: float, risk_pct: float, entry_price: float, stop_loss_pct: float) -> int:
        """
        计算仓位大小
        :param capital: 可用资金
        :param risk_pct: 风险比例
        :param entry_price: 入场价格
        :param stop_loss_pct: 止损比例
        :return: 持仓数量
        """
        risk_amount = capital * risk_pct
        stop_loss_amount = entry_price * stop_loss_pct
        position_size = int(risk_amount / stop_loss_amount)
        return position_size

class TrendStrategy:
    """趋势跟踪策略"""

    def __init__(self,
                 ma_short: int = 20,
                 ma_long: int = 60,
                 atr_period: int = 14,
                 atr_multiplier: float = 2.0,
                 position_size_pct: float = 0.4,
                 max_holding_bars: int = 120,
                 commission_rate: float = 0.0,
                 slippage_pct: float = 0.0):
        """
        初始化趋势跟踪策略
        :param ma_short: 短期均线周期
        :param ma_long: 长期均线周期
        :param atr_period: ATR周期
        :param atr_multiplier: ATR倍数
        :param position_size_pct: 仓位比例
        :param max_holding_bars: 最大持仓K线数
        :param commission_rate: 手续费率
        :param slippage_pct: 滑点比例
        """
        self.ma_short = ma_short
        self.ma_long = ma_long
        self.atr_period = atr_period
        self.atr_multiplier = atr_multiplier
        self.position_size_pct = position_size_pct
        self.max_holding_bars = max_holding_bars
        self.commission_rate = commission_rate
        self.slippage_pct = slippage_pct

    def calculate_ma(self, prices: pd.Series, period: int) -> pd.Series:
        """计算均线"""
        return prices.rolling(window=period).mean()

    def calculate_atr(self, df: pd.DataFrame, period: int = 14) -> pd.Series:
        """计算ATR"""
        high = df['high']
        low = df['low']
        close = df['close']
        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = abs(high - prev_close)
        tr3 = abs(low - prev_close)
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=period).mean()
        return atr

    def calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        计算所有指标
        :param df: K线数据
        :return: 包含指标的DataFrame
        """
        df = df.copy()
        df['ma_short'] = self.calculate_ma(df['close'], self.ma_short)
        df['ma_long'] = self.calculate_ma(df['close'], self.ma_long)
        df['atr'] = self.calculate_atr(df, self.atr_period)
        return df

    def check_entry_signal(self, df: pd.DataFrame, i: int) -> Optional[Dict]:
        """
        检查入场信号
        :param df: K线数据
        :param i: 当前索引
        :return: 入场信号或None
        """
        if i < self.ma_long + 1:
            return None

        ma_short_val = df.iloc[i]['ma_short']
        ma_long_val = df.iloc[i]['ma_long']
        prev_ma_short = df.iloc[i-1]['ma_short']
        prev_ma_long = df.iloc[i-1]['ma_long']

        if np.isnan(ma_short_val) or np.isnan(ma_long_val):
            return None

        current_price = df.iloc[i]['close']
        current_atr = df.iloc[i]['atr']
        if np.isnan(current_atr) or current_atr == 0:
            current_atr = 10

        if prev_ma_short <= prev_ma_long and ma_short_val > ma_long_val:
            stop_loss = current_price - self.atr_multiplier * current_atr
            return {
                'direction': 'BUY',
                'price': current_price,
                'stop_loss': stop_loss
            }
        elif prev_ma_short >= prev_ma_long and ma_short_val < ma_long_val:
            stop_loss = current_price + self.atr_multiplier * current_atr
            return {
                'direction': 'SELL',
                'price': current_price,
                'stop_loss': stop_loss
            }
        return None

    def check_exit_signal(self, position: Dict, df: pd.DataFrame, i: int, current_price: float) -> Optional[str]:
        """
        检查出场信号
        :param position: 持仓信息
        :param df: K线数据
        :param i: 当前索引
        :param current_price: 当前价格
        :return: 出场原因或None
        """
        direction = position['direction']
        entry_price = position['entry_price']
        stop_loss = position['stop_loss']
        bars_held = i - position['entry_bar']

        if direction == 'BUY':
            if current_price <= stop_loss:
                return '止损'
            if bars_held >= self.max_holding_bars:
                return '时间到期'
            if df.iloc[i]['ma_short'] < df.iloc[i]['ma_long'] and bars_held >= 5:
                return '趋势结束'
        else:
            if current_price >= stop_loss:
                return '止损'
            if bars_held >= self.max_holding_bars:
                return '时间到期'
            if df.iloc[i]['ma_short'] > df.iloc[i]['ma_long'] and bars_held >= 5:
                return '趋势结束'
        return None

    def calculate_position_size(self, capital: float, price: float) -> int:
        """
        计算仓位大小
        :param capital: 可用资金
        :param price: 当前价格
        :return: 持仓手数
        """
        trade_capital = capital * self.position_size_pct
        return int(trade_capital / price)