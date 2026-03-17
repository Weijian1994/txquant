"""
回测引擎：连接AKShare/TQSDK拉取数据，执行策略，生成回测结果和CSV文件。
"""
import os
import csv
import time
import pandas as pd
from typing import List, Dict, Any
from datetime import datetime

# 添加项目根目录到路径，以便使用本地的akshare和jsonpath
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# 尝试导入本地的akshare和jsonpath
try:
    import akshare as ak
    AKShare_AVAILABLE = True
except ImportError:
    AKShare_AVAILABLE = False

try:
    from tqsdk import TqApi, TqAuth
    TQSDK_AVAILABLE = True
except ImportError:
    TQSDK_AVAILABLE = False

# 导入策略核心
from strategy import TradingSystem, StockTradingSystem
from app.core.cache import cache


class BacktestEngine:
    """回测引擎"""
    
    def __init__(self):
        self.data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")
        os.makedirs(self.data_dir, exist_ok=True)
    
    def get_future_data(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        """获取期货数据，如果TQSDK不可用则生成模拟数据"""
        # 生成缓存键
        cache_key = f"future_data:{symbol}:{start_date}:{end_date}"
        
        # 尝试从缓存获取
        cached_data = cache.get(cache_key)
        if cached_data:
            print(f"从缓存获取期货数据: {symbol}")
            # 转换为DataFrame
            df = pd.DataFrame(cached_data)
            df['datetime'] = pd.to_datetime(df['datetime'])
            return df
        
        if TQSDK_AVAILABLE:
            try:
                # 使用TQSDK获取数据
                api = TqApi(auth=TqAuth("", ""))  # 无需认证即可获取历史数据
                
                # 转换日期格式
                start = pd.to_datetime(start_date)
                end = pd.to_datetime(end_date)
                
                # 获取K线数据
                klines = api.get_kline_serial(symbol, duration_seconds=60*60*24, start_dt=start, end_dt=end)
                
                # 转换为DataFrame
                df = pd.DataFrame({
                    'datetime': klines['datetime'],
                    'open': klines['open'],
                    'high': klines['high'],
                    'low': klines['low'],
                    'close': klines['close'],
                    'volume': klines['volume']
                })
                
                # 关闭API
                api.close()
                
                if not df.empty:
                    # 缓存数据，有效期24小时
                    cache_data = df.to_dict('records')
                    cache.set(cache_key, cache_data, expire=86400)
                    return df
            except Exception as e:
                print(f"使用TQSDK获取数据失败: {e}")
        
        # TQSDK不可用或获取失败，生成模拟数据
        print(f"生成模拟数据: {symbol}")
        df = self._generate_mock_data(symbol, start_date, end_date)
        
        # 缓存模拟数据，有效期24小时
        cache_data = df.to_dict('records')
        cache.set(cache_key, cache_data, expire=86400)
        
        return df
    
    def _generate_mock_data(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        """生成模拟数据"""
        start = pd.to_datetime(start_date)
        end = pd.to_datetime(end_date)
        dates = pd.date_range(start=start, end=end, freq='D')
        
        # 生成模拟价格数据，基于随机游走
        import numpy as np
        np.random.seed(42)  # 固定随机种子，保证可复现
        
        base_price = 3000  # 基准价格
        prices = [base_price]
        for _ in range(len(dates) - 1):
            change = np.random.normal(0, 0.02)  # 日变化率
            new_price = prices[-1] * (1 + change)
            prices.append(new_price)
        
        # 生成OHLC数据
        opens = prices[:-1] + [prices[0]]
        closes = prices
        highs = [max(o, c) * (1 + np.random.uniform(0, 0.01)) for o, c in zip(opens, closes)]
        lows = [min(o, c) * (1 - np.random.uniform(0, 0.01)) for o, c in zip(opens, closes)]
        volumes = np.random.randint(1000, 10000, len(dates))
        
        df = pd.DataFrame({
            'datetime': dates,
            'open': opens,
            'high': highs,
            'low': lows,
            'close': closes,
            'volume': volumes
        })
        
        return df
    
    def get_stock_data(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        """获取股票数据"""
        # 生成缓存键
        cache_key = f"stock_data:{symbol}:{start_date}:{end_date}"
        
        # 尝试从缓存获取
        cached_data = cache.get(cache_key)
        if cached_data:
            print(f"从缓存获取股票数据: {symbol}")
            # 转换为DataFrame
            df = pd.DataFrame(cached_data)
            df['datetime'] = pd.to_datetime(df['datetime'])
            return df
        
        if AKShare_AVAILABLE:
            try:
                # 使用AKShare获取数据
                print(f"使用AKShare获取数据: {symbol}")
                df = ak.stock_zh_a_hist(
                    symbol=symbol,
                    period="daily",
                    start_date=start_date.replace('-', ''),
                    end_date=end_date.replace('-', ''),
                    adjust="qfq"
                )
                
                # 重命名列
                df = df.rename(columns={
                    '日期': 'datetime',
                    '开盘': 'open',
                    '最高': 'high',
                    '最低': 'low',
                    '收盘': 'close',
                    '成交量': 'volume'
                })
                
                # 转换日期格式
                df['datetime'] = pd.to_datetime(df['datetime'])
                
                # 按日期排序
                df = df.sort_values(by='datetime')
                
                # 缓存数据，有效期24小时
                cache_data = df.to_dict('records')
                cache.set(cache_key, cache_data, expire=86400)
                
                return df
            except Exception as e:
                print(f"使用AKShare获取数据失败: {e}")
        
        # AKShare不可用或获取失败，生成模拟数据
        print(f"生成模拟数据: {symbol}")
        df = self._generate_mock_data(symbol, start_date, end_date)
        
        # 缓存模拟数据，有效期24小时
        cache_data = df.to_dict('records')
        cache.set(cache_key, cache_data, expire=86400)
        
        return df
    
    def _calculate_stats(self, trades: List[Dict]) -> Dict[str, Any]:
        """计算回测统计指标"""
        if not trades:
            return {
                'total_trades': 0,
                'win_rate': 0,
                'total_pnl': 0,
                'max_drawdown': 0,
                'avg_win': 0,
                'avg_loss': 0,
                'profit_factor': 0
            }
        
        # 筛选已平仓交易
        closed_trades = [t for t in trades if t.get('status') == 'closed']
        
        if not closed_trades:
            return {
                'total_trades': 0,
                'win_rate': 0,
                'total_pnl': 0,
                'max_drawdown': 0,
                'avg_win': 0,
                'avg_loss': 0,
                'profit_factor': 0
            }
        
        total_trades = len(closed_trades)
        winning_trades = [t for t in closed_trades if t.get('pnl', 0) > 0]
        losing_trades = [t for t in closed_trades if t.get('pnl', 0) <= 0]
        
        win_rate = len(winning_trades) / total_trades if total_trades > 0 else 0
        total_pnl = sum(t.get('pnl', 0) for t in closed_trades)
        
        avg_win = sum(t.get('pnl', 0) for t in winning_trades) / len(winning_trades) if winning_trades else 0
        avg_loss = sum(t.get('pnl', 0) for t in losing_trades) / len(losing_trades) if losing_trades else 0
        
        total_win = sum(t.get('pnl', 0) for t in winning_trades)
        total_loss = abs(sum(t.get('pnl', 0) for t in losing_trades))
        profit_factor = total_win / total_loss if total_loss > 0 else float('inf')
        
        # 计算最大回撤
        sorted_trades = sorted(closed_trades, key=lambda x: x.get('timestamp', datetime.now()))
        cumulative_pnl = []
        current_pnl = 0
        peak = 0
        max_drawdown = 0
        
        for trade in sorted_trades:
            current_pnl += trade.get('pnl', 0)
            cumulative_pnl.append(current_pnl)
            
            if current_pnl > peak:
                peak = current_pnl
            
            if peak > 0:
                drawdown = (peak - current_pnl) / peak
                if drawdown > max_drawdown:
                    max_drawdown = drawdown
        
        return {
            'total_trades': total_trades,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'max_drawdown': max_drawdown,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'profit_factor': profit_factor
        }
    
    def execute_strategy(self, symbol: str, df: pd.DataFrame, initial_capital: float) -> Dict[str, Any]:
        """执行策略 - 根据品种类型选择合适的交易系统"""
        if df.empty:
            return {
                'status': 'failed',
                'message': '数据为空',
                'stats': {},
                'trades': []
            }
        
        try:
            # 初始化交易系统
            if len(symbol) == 6 and symbol.isdigit():
                # 股票
                system = StockTradingSystem(total_capital=initial_capital)
                print(f"使用股票交易系统: {symbol}")
            else:
                # 期货
                system = TradingSystem(total_capital=initial_capital)
                print(f"使用期货交易系统: {symbol}")
            
            # 设置datetime为索引（如果还没有的话）
            if 'datetime' in df.columns and not isinstance(df.index, pd.DatetimeIndex):
                df = df.set_index('datetime')
            
            # 执行策略
            print(f"\n执行回测策略: {symbol}")
            system.execute_strategy(symbol, df)
            
            # 获取交易记录
            trades = system.executor.trade_log
            
            # 计算统计指标
            stats = self._calculate_stats(trades)
            
            return {
                'status': 'completed',
                'message': '回测完成',
                'stats': stats,
                'trades': trades
            }
            
        except Exception as e:
            print(f"策略执行失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                'status': 'failed',
                'message': f'策略执行失败: {str(e)}',
                'stats': {},
                'trades': []
            }
    
    def generate_csv(self, trades: List[Dict[str, Any]], file_path: str) -> bool:
        """生成回测结果CSV文件"""
        try:
            with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                # 写入表头
                writer.writerow(['datetime', 'symbol', 'direction', 'entry_price', 'stop_loss', 'take_profit', 'position_size', 'pnl', 'exit_reason', 'market_stage', 'trade_role'])
                # 写入交易数据
                for trade in trades:
                    writer.writerow([
                        trade.get('timestamp', ''),
                        trade.get('symbol', ''),
                        trade.get('direction', ''),
                        trade.get('entry_price', ''),
                        trade.get('stop_loss', ''),
                        trade.get('take_profit', ''),
                        trade.get('position_size', ''),
                        trade.get('pnl', ''),
                        trade.get('exit_reason', ''),
                        trade.get('market_stage', ''),
                        trade.get('trade_role', '')
                    ])
            print(f"CSV文件生成成功: {file_path}")
            return True
        except Exception as e:
            print(f"CSV文件生成失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def run_backtest(self, symbols: List[str], start_date: str, end_date: str, initial_capital: float) -> Dict[str, Any]:
        """运行回测"""
        all_trades = []
        results = {}
        
        # 为每个品种分配资金
        capital_per_symbol = initial_capital / len(symbols) if symbols else initial_capital
        
        for symbol in symbols:
            print(f"\n{'='*60}")
            print(f"回测品种: {symbol}")
            print(f"{'='*60}")
            
            # 获取数据
            if len(symbol) == 6 and symbol.isdigit():
                df = self.get_stock_data(symbol, start_date, end_date)
            else:
                df = self.get_future_data(symbol, start_date, end_date)
            
            if df.empty:
                print(f"警告: {symbol} 数据为空，跳过")
                continue
            
            # 执行策略
            result = self.execute_strategy(symbol, df, capital_per_symbol)
            results[symbol] = result
            
            if result['status'] == 'completed':
                all_trades.extend(result['trades'])
        
        # 计算总体统计
        total_stats = self._calculate_stats(all_trades)
        total_stats['initial_capital'] = initial_capital
        total_stats['final_capital'] = initial_capital + total_stats.get('total_pnl', 0)
        
        # 生成CSV
        timestamp = int(time.time())
        csv_filename = f"backtest_{timestamp}.csv"
        csv_file = os.path.join(self.data_dir, csv_filename)
        self.generate_csv(all_trades, csv_file)
        
        return {
            'status': 'completed',
            'results': results,
            'stats': total_stats,
            'csv_file': csv_filename
        }


# 单例模式
_backtest_engine_instance = None

def get_backtest_engine() -> BacktestEngine:
    """获取回测引擎实例"""
    global _backtest_engine_instance
    if _backtest_engine_instance is None:
        _backtest_engine_instance = BacktestEngine()
    return _backtest_engine_instance
