"""
回测引擎：连接AKShare/TQSDK拉取数据，执行策略，生成回测结果和CSV文件。
"""
import os
import csv
import time
import pandas as pd
from typing import List, Dict, Any

# 尝试导入AKShare和TQSDK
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


class BacktestEngine:
    """回测引擎"""
    
    def __init__(self):
        self.data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")
        os.makedirs(self.data_dir, exist_ok=True)
    
    def get_future_data(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        """获取期货数据"""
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
                
                return df
            except Exception as e:
                print(f"使用TQSDK获取数据失败: {e}")
                return pd.DataFrame()
        else:
            print("TQSDK未安装，无法获取期货数据")
            return pd.DataFrame()
    
    def get_stock_data(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        """获取股票数据"""
        if AKShare_AVAILABLE:
            try:
                # 使用AKShare获取数据
                df = ak.stock_zh_a_hist(
                    symbol=symbol,
                    period="daily",
                    start_date=start_date,
                    end_date=end_date,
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
                
                return df
            except Exception as e:
                print(f"使用AKShare获取数据失败: {e}")
                return pd.DataFrame()
        else:
            print("AKShare未安装，无法获取股票数据")
            return pd.DataFrame()
    
    def execute_strategy(self, df: pd.DataFrame, initial_capital: float) -> Dict[str, Any]:
        """执行策略"""
        if df.empty:
            return {
                'status': 'failed',
                'message': '数据为空',
                'stats': {},
                'trades': []
            }
        
        # 初始化回测参数
        capital = initial_capital
        position = 0
        trades = []
        
        # 简单的移动平均线策略
        df['ma5'] = df['close'].rolling(window=5).mean()
        df['ma20'] = df['close'].rolling(window=20).mean()
        
        for i in range(1, len(df)):
            # 金叉：MA5上穿MA20
            if df['ma5'].iloc[i] > df['ma20'].iloc[i] and df['ma5'].iloc[i-1] <= df['ma20'].iloc[i-1]:
                if position == 0:
                    # 买入
                    position = capital / df['close'].iloc[i]
                    capital = 0
                    trades.append({
                        'datetime': df['datetime'].iloc[i],
                        'action': 'buy',
                        'price': df['close'].iloc[i],
                        'volume': position,
                        'capital': capital
                    })
            # 死叉：MA5下穿MA20
            elif df['ma5'].iloc[i] < df['ma20'].iloc[i] and df['ma5'].iloc[i-1] >= df['ma20'].iloc[i-1]:
                if position > 0:
                    # 卖出
                    capital = position * df['close'].iloc[i]
                    trades.append({
                        'datetime': df['datetime'].iloc[i],
                        'action': 'sell',
                        'price': df['close'].iloc[i],
                        'volume': position,
                        'capital': capital
                    })
                    position = 0
        
        # 回测结束时卖出所有持仓
        if position > 0:
            capital = position * df['close'].iloc[-1]
            trades.append({
                'datetime': df['datetime'].iloc[-1],
                'action': 'sell',
                'price': df['close'].iloc[-1],
                'volume': position,
                'capital': capital
            })
            position = 0
        
        # 计算回测统计指标
        total_return = (capital - initial_capital) / initial_capital * 100
        max_drawdown = 0
        peak = initial_capital
        
        for trade in trades:
            if trade['action'] == 'sell':
                current_capital = trade['capital']
                if current_capital > peak:
                    peak = current_capital
                drawdown = (peak - current_capital) / peak * 100
                if drawdown > max_drawdown:
                    max_drawdown = drawdown
        
        stats = {
            'initial_capital': initial_capital,
            'final_capital': capital,
            'total_return': total_return,
            'max_drawdown': max_drawdown,
            'trade_count': len(trades) // 2  # 每笔完整交易包含买入和卖出
        }
        
        return {
            'status': 'completed',
            'message': '回测完成',
            'stats': stats,
            'trades': trades
        }
    
    def generate_csv(self, trades: List[Dict[str, Any]], file_path: str) -> bool:
        """生成回测结果CSV文件"""
        try:
            with open(file_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                # 写入表头
                writer.writerow(['datetime', 'action', 'price', 'volume', 'capital'])
                # 写入交易数据
                for trade in trades:
                    writer.writerow([
                        trade['datetime'],
                        trade['action'],
                        trade['price'],
                        trade['volume'],
                        trade['capital']
                    ])
            print(f"CSV文件生成成功: {file_path}")
            return True
        except Exception as e:
            print(f"CSV文件生成失败: {e}")
            return False
    
    def run_backtest(self, symbols: List[str], start_date: str, end_date: str, initial_capital: float) -> Dict[str, Any]:
        """运行回测"""
        results = {}
        all_trades = []
        
        for symbol in symbols:
            if len(symbol) == 6 and symbol.isdigit():
                df = self.get_stock_data(symbol, start_date, end_date)
            else:
                df = self.get_future_data(symbol, start_date, end_date)
            
            result = self.execute_strategy(df, initial_capital / len(symbols))
            results[symbol] = result
            all_trades.extend(result['trades'])
        
        total_initial = initial_capital
        total_final = sum([r['stats']['final_capital'] for r in results.values()]) if results else initial_capital
        total_return = (total_final - total_initial) / total_initial * 100 if total_initial > 0 else 0
        
        timestamp = int(time.time())
        csv_filename = f"backtest_{timestamp}.csv"
        csv_file = os.path.join(self.data_dir, csv_filename)
        self.generate_csv(all_trades, csv_file)
        
        return {
            'status': 'completed',
            'results': results,
            'stats': {
                'initial_capital': total_initial,
                'final_capital': total_final,
                'total_return': total_return,
                'total_trades': len(all_trades) // 2 if all_trades else 0
            },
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
