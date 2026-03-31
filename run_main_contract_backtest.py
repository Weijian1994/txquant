# -*- coding: utf-8 -*-
"""
使用主连合约运行策略回测
"""
import sys
import os
import pandas as pd
import numpy as np
import tqsdk

# 添加项目根目录和 backend 目录到 Python 路径
backend_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backend')
sys.path.append(backend_dir)
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# 设置数据库配置
db_path = os.path.join(backend_dir, 'txquant.db')
os.environ['DATABASE_URL'] = f'sqlite:///{db_path}'

from strategy.trading_system import TradingSystem
from backend.engine.backtest_engine import get_main_contract_code

def get_tqsdk_data(symbol, duration_seconds=60, start_date='2026-03-01', end_date='2026-03-31'):
    """使用TQSDK获取真实历史数据"""
    print(f"正在从TQSDK获取 {symbol} 的历史数据...")
    print(f"时间范围: {start_date} 到 {end_date}")
    
    # 导入配置
    try:
        from backend.app.config import settings
        account_id = settings.future_sim_account_id
        password = settings.future_sim_password
    except Exception:
        print("无法加载配置，请设置环境变量 TQSDK_ACCOUNT 和 TQSDK_PASSWORD")
        import os
        account_id = os.environ.get('TQSDK_ACCOUNT')
        password = os.environ.get('TQSDK_PASSWORD')
        if not account_id or not password:
            print("环境变量未设置，无法连接TQSDK")
            return None
    
    # 创建TQSDK实例
    api = tqsdk.TqApi(auth=tqsdk.TqAuth(account_id, password))
    
    try:
        # 转换日期格式
        start = pd.to_datetime(start_date)
        end = pd.to_datetime(end_date)
        
        # 获取K线数据
        klines = api.get_kline_serial(symbol, duration_seconds=duration_seconds, start_dt=start, end_dt=end)
        
        # 等待数据加载完成
        api.wait_update()
        
        # 构建DataFrame
        df = pd.DataFrame({
            'datetime': klines['datetime'],
            'open': klines['open'],
            'high': klines['high'],
            'low': klines['low'],
            'close': klines['close'],
            'volume': klines['volume']
        })
        
        # 转换时间格式
        try:
            # 尝试不同的时间戳格式
            if len(df) > 0 and df['datetime'].iloc[0] > 1e15:
                # 微秒级时间戳
                df['datetime'] = pd.to_datetime(df['datetime'], unit='us')
            else:
                # 毫秒级时间戳
                df['datetime'] = pd.to_datetime(df['datetime'], unit='ms')
        except Exception as e:
            print(f"时间戳转换失败: {e}")
            # 如果转换失败，使用当前时间范围
            df['datetime'] = pd.date_range(start=start, periods=len(df), freq='T')
        df.set_index('datetime', inplace=True)
        
        print(f"数据获取完成: {len(df)} 根K线")
        if len(df) > 0:
            print(f"实际时间范围: {df.index.min()} 到 {df.index.max()}")
            print(f"价格范围: {df['close'].min():.2f} - {df['close'].max():.2f}")
        
        return df
    finally:
        api.close()

def generate_test_data(symbol):
    """生成测试数据"""
    # 生成模拟K线数据（上涨趋势）
    np.random.seed(42)
    dates = pd.date_range('2024-01-01', periods=300, freq='1T')
    
    # 根据不同品种设置不同的基础价格
    base_price = 3000
    if 'ag' in symbol:
        base_price = 6000
    elif 'rb' in symbol:
        base_price = 3000
    elif 'cu' in symbol:
        base_price = 70000
    
    trend = np.linspace(0, base_price * 0.1, 300)  # 10%的趋势幅度
    noise = np.random.normal(0, base_price * 0.005, 300)  # 0.5%的噪音
    close = base_price + trend + noise
    high = close + np.random.uniform(0, base_price * 0.002, 300)
    low = close - np.random.uniform(0, base_price * 0.002, 300)
    open_price = np.roll(close, 1)
    open_price[0] = base_price
    volume = np.random.uniform(2000, 8000, 300)
    
    df = pd.DataFrame({
        'datetime': dates,
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    })
    
    df.set_index('datetime', inplace=True)
    return df

def run_main_contract_backtest():
    """运行主连合约回测"""
    print("开始使用主连合约运行策略回测...")
    print("="*60)
    
    # 测试多个品种的主连合约
    symbols = ['rb2605', 'ag2608', 'cu2604']
    
    for symbol in symbols:
        print(f"\n测试品种: {symbol}")
        print("-" * 40)
        
        # 获取主连合约代码
        main_contract = get_main_contract_code(symbol)
        print(f"主连合约: {main_contract}")
        
        # 使用TQSDK获取真实历史数据
        df = get_tqsdk_data(main_contract, duration_seconds=900, start_date='2026-03-01', end_date='2026-03-30')
        
        # 初始化交易系统
        system = TradingSystem(total_capital=100000)
        
        # 执行策略
        print("\n执行策略...")
        signals = system.execute_strategy(main_contract, df, 1.3, 1.3, 1.3)
        
        print(f"生成信号数量: {len(signals)}")
        for i, signal in enumerate(signals):
            print(f"信号 {i+1}:")
            print(f"  方向: {signal.direction}")
            print(f"  入场价格: {signal.entry_price:.2f}")
            print(f"  止损: {signal.stop_loss:.2f}")
            print(f"  止盈: {signal.take_profit:.2f}")
            print(f"  风险回报比: {signal.risk_reward_ratio:.2f}")
            print(f"  置信度: {signal.confidence:.2f}")
            print(f"  信号类型: {signal.signal_type}")
        
        # 执行回测
        print("\n执行回测...")
        system.execute_backtest(main_contract, df, min_data_length=120, verbose=True)
        
        # 生成回测报告
        print("\n生成回测报告...")
        report = system.executor.generate_trade_execution_report()
        
        if 'trades' in report:
            print(f"总交易次数: {len(report['trades'])}")
            print(f"总盈亏: {report['statistics']['total_pnl']:.2f}")
            print(f"胜率: {report['statistics']['win_rate']:.2%}")
        else:
            print("暂无交易记录")
        
        print("-" * 40)

if __name__ == "__main__":
    run_main_contract_backtest()
