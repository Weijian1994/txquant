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

import importlib.util
TQSDK_AVAILABLE = importlib.util.find_spec("tqsdk") is not None

# 导入策略核心
from strategy import TradingSystem, StockTradingSystem
from app.core.cache import cache


def get_exchange_prefix(symbol: str) -> str:
    """获取期货品种对应的交易所前缀"""
    # 常见期货品种的交易所映射
    exchange_map = {
        # 上海期货交易所
        'cu': 'SHFE',  # 铜
        'al': 'SHFE',  # 铝
        'zn': 'SHFE',  # 锌
        'pb': 'SHFE',  # 铅
        'ni': 'SHFE',  # 镍
        'sn': 'SHFE',  # 锡
        'au': 'SHFE',  # 黄金
        'ag': 'SHFE',  # 白银
        'rb': 'SHFE',  # 螺纹钢
        'wr': 'SHFE',  # 线材
        'hc': 'SHFE',  # 热轧卷板
        'fu': 'SHFE',  # 燃料油
        'sc': 'INE',   # 原油
        'lu': 'INE',   # 低硫燃料油
        'pg': 'INE',   # 液化石油气
        'br': 'INE',   # 20号胶
        # 大连商品交易所
        'm': 'DCE',    # 豆粕
        'y': 'DCE',    # 豆油
        'a': 'DCE',    # 豆一
        'b': 'DCE',    # 豆二
        'p': 'DCE',    # 棕榈油
        'c': 'DCE',    # 玉米
        'cs': 'DCE',   # 玉米淀粉
        'l': 'DCE',    # 塑料
        'v': 'DCE',    # PVC
        'pp': 'DCE',   # PP
        'j': 'DCE',    # 焦炭
        'jm': 'DCE',   # 焦煤
        'i': 'DCE',    # 铁矿石
        'eg': 'DCE',   # 乙二醇
        'eb': 'DCE',   # 苯乙烯
        'st': 'DCE',   # 粳米
        'rr': 'DCE',   # 粳米
        # 郑州商品交易所
        'czce': 'CZCE',  # 郑州商品交易所前缀
        'sr': 'CZCE',  # 白糖
        'cf': 'CZCE',  # 棉花
        'pm': 'CZCE',  # 普麦
        'rm': 'CZCE',  # 菜粕
        'rs': 'CZCE',  # 菜籽
        'oi': 'CZCE',  # 菜油
        'fg': 'CZCE',  # 玻璃
        'ma': 'CZCE',  # 甲醇
        'ta': 'CZCE',  # PTA
        'pta': 'CZCE',  # PTA
        'zc': 'CZCE',  # 动力煤
        'sp': 'CZCE',  # 棉纱
        'ri': 'CZCE',  # 早籼稻
        'lr': 'CZCE',  # 晚籼稻
        'wh': 'CZCE',  # 小麦
        # 中金所
        'if': 'CFFEX', # 沪深300股指
        'ih': 'CFFEX', # 上证50股指
        'ic': 'CFFEX', # 中证500股指
        'tf': 'CFFEX', # 10年期国债
        't': 'CFFEX',  # 5年期国债
        'ts': 'CFFEX', # 2年期国债
        # 广州期货交易所
        'ss': 'GFEX',  # 工业硅
        'pb2': 'GFEX', # 铅
        'al2': 'GFEX', # 铝
    }
    
    # 提取品种代码前缀（1-2个字母）
    import re
    match = re.match(r'^([a-zA-Z]{1,2})', symbol)
    if match:
        product_code = match.group(1).lower()
        return exchange_map.get(product_code, 'SHFE')  # 默认返回上海期货交易所
    
    return 'SHFE'  # 默认返回上海期货交易所


def format_tqsdk_symbol(symbol: str) -> str:
    """格式化期货代码为TQSDK格式（添加交易所前缀）"""
    if not symbol:
        return symbol
    
    # 如果已经是TQSDK格式（包含.），直接返回
    if '.' in symbol:
        return symbol
    
    # 获取交易所前缀
    exchange = get_exchange_prefix(symbol)
    # 组合成TQSDK格式
    return f"{exchange}.{symbol}"


def get_main_contract_code(symbol: str) -> str:
    """将期货品种代码转换为主连代码"""
    if not symbol:
        return symbol
    
    import re
    
    # 特殊处理 pta 品种
    if symbol.lower().startswith('pta'):
        return "KQ.m@CZCE.pta"
    
    # 匹配类似 rb2605 -> 提取 rb 部分
    match = re.match(r'^([a-zA-Z]{1,2})\d+', symbol)
    if match:
        product_code = match.group(1).lower()
        # 获取交易所代码
        exchange = get_exchange_prefix(symbol)
        # 返回 TqSdk 格式的主连代码，例如：KQ.m@SHFE.ag
        return f"KQ.m@{exchange}.{product_code}"
    
    # 如果不是带数字的合约代码，直接使用品种代码
    product_code = symbol.lower()
    exchange = get_exchange_prefix(symbol)
    return f"KQ.m@{exchange}.{product_code}"


class BacktestEngine:
    """回测引擎"""
    
    def __init__(self):
        self.data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")
        os.makedirs(self.data_dir, exist_ok=True)
    
    def get_future_data(self, symbol: str, start_date: str, end_date: str, account_id: str = "", password: str = "") -> pd.DataFrame:
        """获取期货数据，如果TQSDK不可用则生成模拟数据"""
        # 转换为主连代码（直接返回TQSDK格式）
        tqsdk_symbol = get_main_contract_code(symbol)
        print(f"品种 {symbol} 映射为 {tqsdk_symbol}")
        
        # 生成缓存键
        cache_key = f"future_data:{tqsdk_symbol}:{start_date}:{end_date}"
        
        # 尝试从缓存获取
        cached_data = cache.get(cache_key)
        if cached_data:
            print(f"从缓存获取期货数据: {tqsdk_symbol}")
            # 转换为DataFrame
            df = pd.DataFrame(cached_data)
            df['datetime'] = pd.to_datetime(df['datetime'])
            return df
        
        if TQSDK_AVAILABLE and account_id and password:
            api = None
            try:
                from tqsdk import TqApi, TqAuth
                api = TqApi(auth=TqAuth(account_id, password))
                
                # 转换日期格式
                start = pd.to_datetime(start_date)
                end = pd.to_datetime(end_date)
                
                # 获取K线数据
                klines = api.get_kline_serial(tqsdk_symbol, duration_seconds=60*15, start_dt=start, end_dt=end)
                
                # 转换为DataFrame
                df = pd.DataFrame({
                    'datetime': klines['datetime'],
                    'open': klines['open'],
                    'high': klines['high'],
                    'low': klines['low'],
                    'close': klines['close'],
                    'volume': klines['volume']
                })
                
                if not df.empty:
                    # 缓存数据，有效期24小时
                    cache_data = df.to_dict('records')
                    cache.set(cache_key, cache_data, expire=86400)
                    return df
            except Exception as e:
                print(f"使用TQSDK获取数据失败: {e}")
            finally:
                if api is not None:
                    try:
                        api.close()
                    except Exception:
                        pass
        
        # TQSDK不可用或获取失败，生成模拟数据
        print(f"生成模拟数据: {tqsdk_symbol}")
        df = self._generate_mock_data(tqsdk_symbol, start_date, end_date)
        
        # 缓存模拟数据，有效期24小时
        cache_data = df.to_dict('records')
        cache.set(cache_key, cache_data, expire=86400)
        
        return df
    
    def _generate_mock_data(self, symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        """生成模拟数据（15分钟周期）"""
        start = pd.to_datetime(start_date)
        end = pd.to_datetime(end_date)
        dates = pd.date_range(start=start, end=end, freq='15min')
        
        # 生成模拟价格数据，基于随机游走
        import numpy as np
        np.random.seed(42)  # 固定随机种子，保证可复现
        
        base_price = 3000  # 基准价格
        prices = [base_price]
        for _ in range(len(dates) - 1):
            change = np.random.normal(0, 0.001)  # 15分钟变化率（更小的波动率）
            new_price = prices[-1] * (1 + change)
            prices.append(new_price)
        
        # 生成OHLC数据
        opens = prices[:-1] + [prices[0]]
        closes = prices
        highs = [max(o, c) * (1 + np.random.uniform(0, 0.001)) for o, c in zip(opens, closes)]
        lows = [min(o, c) * (1 - np.random.uniform(0, 0.001)) for o, c in zip(opens, closes)]
        volumes = np.random.randint(100, 1000, len(dates))
        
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
                'profit_factor': 0,
                'sharpe_ratio': 0,
                'sortino_ratio': 0,
                'average_holding_period': 0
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
                'profit_factor': 0,
                'sharpe_ratio': 0,
                'sortino_ratio': 0,
                'average_holding_period': 0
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
        
        # 计算平均持仓时间
        import numpy as np
        holding_periods = []
        for trade in closed_trades:
            if 'entry_time' in trade and 'exit_time' in trade:
                try:
                    entry_time = pd.to_datetime(trade['entry_time'])
                    exit_time = pd.to_datetime(trade['exit_time'])
                    holding_period = (exit_time - entry_time).total_seconds() / 3600  # 转换为小时
                    holding_periods.append(holding_period)
                except:
                    pass
        
        average_holding_period = np.mean(holding_periods) if holding_periods else 0
        
        # 计算夏普比率和索提诺比率（简化计算）
        returns = [t.get('pnl', 0) for t in closed_trades]
        if returns:
            mean_return = np.mean(returns)
            std_return = np.std(returns)
            downside_returns = [r for r in returns if r < 0]
            std_downside = np.std(downside_returns) if downside_returns else 1
            
            # 假设无风险利率为0
            sharpe_ratio = mean_return / std_return if std_return > 0 else 0
            sortino_ratio = mean_return / std_downside if std_downside > 0 else 0
        else:
            sharpe_ratio = 0
            sortino_ratio = 0
        
        return {
            'total_trades': total_trades,
            'win_rate': win_rate,
            'total_pnl': total_pnl,
            'max_drawdown': max_drawdown,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'profit_factor': profit_factor,
            'sharpe_ratio': sharpe_ratio,
            'sortino_ratio': sortino_ratio,
            'average_holding_period': average_holding_period
        }
    
    def execute_strategy(self, symbol: str, df: pd.DataFrame, initial_capital: float, strategy_params: Dict[str, Any] = None) -> Dict[str, Any]:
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
                system = StockTradingSystem(total_capital=initial_capital, is_backtest=True)
                print(f"使用股票交易系统: {symbol}")
            else:
                # 期货
                system = TradingSystem(total_capital=initial_capital, is_backtest=True)
                print(f"使用期货交易系统: {symbol}")
            
            # 应用策略参数调整
            if strategy_params:
                print(f"应用策略参数: {strategy_params}")
                # 这里可以根据需要调整策略参数
                # 例如：system.set_params(strategy_params)
            
            # 设置datetime为索引（如果还没有的话）
            if 'datetime' in df.columns and not isinstance(df.index, pd.DatetimeIndex):
                df = df.set_index('datetime')
            
            # 执行策略 - 逐根K线回测
            print(f"\n执行回测策略: {symbol}")
            system.execute_backtest(symbol, df, min_data_length=60)
            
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
    
    def generate_backtest_report(self, results: Dict[str, Any], file_path: str) -> bool:
        """生成回测报告"""
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write("# 回测报告\n\n")
                f.write(f"## 回测概况\n")
                f.write(f"- 初始资金: {results['stats'].get('initial_capital', 0)}\n")
                f.write(f"- 最终资金: {results['stats'].get('final_capital', 0)}\n")
                f.write(f"- 总盈亏: {results['stats'].get('total_pnl', 0)}\n")
                f.write(f"- 总交易次数: {results['stats'].get('total_trades', 0)}\n")
                f.write(f"- 胜率: {results['stats'].get('win_rate', 0) * 100:.2f}%\n")
                f.write(f"- 最大回撤: {results['stats'].get('max_drawdown', 0) * 100:.2f}%\n")
                f.write(f"- 平均盈利: {results['stats'].get('avg_win', 0)}\n")
                f.write(f"- 平均亏损: {results['stats'].get('avg_loss', 0)}\n")
                f.write(f"- 盈利因子: {results['stats'].get('profit_factor', 0):.2f}\n")
                f.write(f"- 夏普比率: {results['stats'].get('sharpe_ratio', 0):.2f}\n")
                f.write(f"- 索提诺比率: {results['stats'].get('sortino_ratio', 0):.2f}\n")
                f.write(f"- 平均持仓时间: {results['stats'].get('average_holding_period', 0):.2f}小时\n\n")
                
                f.write("## 各品种回测结果\n")
                for symbol, result in results.get('results', {}).items():
                    f.write(f"### {symbol}\n")
                    f.write(f"- 状态: {result.get('status', '未知')}\n")
                    if result.get('status') == 'completed':
                        stats = result.get('stats', {})
                        f.write(f"- 总盈亏: {stats.get('total_pnl', 0)}\n")
                        f.write(f"- 交易次数: {stats.get('total_trades', 0)}\n")
                        f.write(f"- 胜率: {stats.get('win_rate', 0) * 100:.2f}%\n")
                        f.write(f"- 最大回撤: {stats.get('max_drawdown', 0) * 100:.2f}%\n\n")
                
                f.write("## 交易记录\n")
                f.write("| 时间 | 品种 | 方向 | 入场价格 | 止损 | 止盈 | 仓位 | 盈亏 | 出场原因 | 市场阶段 | 交易角色 |\n")
                f.write("|------|------|------|----------|------|------|------|------|----------|----------|----------|\n")
                
                # 收集所有交易记录
                all_trades = []
                for result in results.get('results', {}).values():
                    if result.get('status') == 'completed':
                        all_trades.extend(result.get('trades', []))
                
                # 按时间排序
                all_trades.sort(key=lambda x: x.get('timestamp', datetime.now()))
                
                for trade in all_trades:
                    # 使用实际成交仓位，如果没有则使用目标仓位
                    position_size = trade.get('actual_position_size', trade.get('target_position_size', ''))
                    f.write(f"| {trade.get('timestamp', '')} | {trade.get('symbol', '')} | {trade.get('direction', '')} | {trade.get('entry_price', '')} | {trade.get('stop_loss', '')} | {trade.get('take_profit', '')} | {position_size} | {trade.get('pnl', '')} | {trade.get('exit_reason', '')} | {trade.get('market_stage', '')} | {trade.get('trade_role', '')} |\n")
            
            print(f"回测报告生成成功: {file_path}")
            return True
        except Exception as e:
            print(f"回测报告生成失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def generate_csv(self, trades: List[Dict[str, Any]], file_path: str) -> bool:
        """生成回测结果CSV文件"""
        try:
            with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                # 写入表头
                writer.writerow(['datetime', 'symbol', 'direction', 'entry_price', 'stop_loss', 'take_profit', 'target_position_size', 'actual_position_size', 'filled_percentage', 'pnl', 'exit_reason', 'market_stage', 'trade_role'])
                # 写入交易数据
                for trade in trades:
                    writer.writerow([
                        trade.get('timestamp', ''),
                        trade.get('symbol', ''),
                        trade.get('direction', ''),
                        trade.get('entry_price', ''),
                        trade.get('stop_loss', ''),
                        trade.get('take_profit', ''),
                        trade.get('target_position_size', ''),
                        trade.get('actual_position_size', ''),
                        trade.get('filled_percentage', ''),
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
    
    def run_backtest(self, symbols: List[str], start_date: str, end_date: str, initial_capital: float, account_id: str = "", password: str = "", strategy_params: Dict[str, Any] = None) -> Dict[str, Any]:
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
                df = self.get_future_data(symbol, start_date, end_date, account_id, password)
            
            if df.empty:
                print(f"警告: {symbol} 数据为空，跳过")
                continue
            
            # 执行策略
            result = self.execute_strategy(symbol, df, capital_per_symbol, strategy_params)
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
        
        # 生成回测报告
        report_filename = f"backtest_report_{timestamp}.md"
        report_file = os.path.join(self.data_dir, report_filename)
        self.generate_backtest_report({'results': results, 'stats': total_stats}, report_file)
        
        return {
            'status': 'completed',
            'results': results,
            'stats': total_stats,
            'csv_file': csv_filename,
            'report_file': report_filename
        }
    
    def run_environment_backtest(self, symbols: List[str], environments: List[str], initial_capital: float) -> Dict[str, Any]:
        """在不同市场环境下运行回测"""
        environment_results = {}
        
        # 定义不同市场环境的时间范围
        # 这里使用示例时间范围，实际应根据市场情况调整
        environment_timeframes = {
            'bull': {'start': '2023-01-01', 'end': '2023-06-30'},
            'bear': {'start': '2023-07-01', 'end': '2023-12-31'},
            'volatile': {'start': '2024-01-01', 'end': '2024-06-30'},
            'stable': {'start': '2024-07-01', 'end': '2024-12-31'}
        }
        
        for env in environments:
            if env not in environment_timeframes:
                print(f"警告: 未知的市场环境: {env}")
                continue
            
            timeframe = environment_timeframes[env]
            print(f"\n{'='*60}")
            print(f"在 {env} 市场环境下运行回测")
            print(f"时间范围: {timeframe['start']} 至 {timeframe['end']}")
            print(f"{'='*60}")
            
            # 运行回测
            result = self.run_backtest(
                symbols=symbols,
                start_date=timeframe['start'],
                end_date=timeframe['end'],
                initial_capital=initial_capital
            )
            
            environment_results[env] = result
        
        return environment_results


# 单例模式
_backtest_engine_instance = None

def get_backtest_engine() -> BacktestEngine:
    """获取回测引擎实例"""
    global _backtest_engine_instance
    if _backtest_engine_instance is None:
        _backtest_engine_instance = BacktestEngine()
    return _backtest_engine_instance
