import pandas as pd
import numpy as np
import sys
import os

# 添加项目根目录到Python路径
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from strategy.trading_system import TradingSystem, ChinaMarketUtils

# 创建符合中国市场特点的测试数据
def create_china_market_data():
    # 创建100条K线数据（中国市场交易时间）
    dates = []
    for i in range(100):
        # 模拟中国市场交易时间：上午9:30-11:30，下午13:00-15:00
        if i < 12:
            # 上午交易时间
            hour = 9 + (i // 6)
            minute = 30 + (i % 6) * 10
            # 确保分钟数在0-59之间
            if minute >= 60:
                hour += 1
                minute -= 60
            if hour == 11 and minute > 30:
                hour = 13
                minute = 0
        else:
            # 下午交易时间
            hour = 13 + (i % 4)
            minute = (i % 6) * 10
            # 确保分钟数在0-59之间
            if minute >= 60:
                hour += 1
                minute -= 60
            if hour >= 15:
                hour = 9
                minute = 30
        dates.append(pd.Timestamp(f'2026-01-01 {hour:02d}:{minute:02d}'))
    
    # 创建一个符合中国市场特点的价格序列
    # 前50根K线震荡，后50根K线形成趋势
    base_price = 3000
    close = []
    
    # 前50根K线：震荡市
    for i in range(50):
        price = base_price + np.sin(i/5) * 50 + np.random.normal(0, 10, 1)[0]
        close.append(price)
    
    # 后50根K线：趋势市（上涨）
    for i in range(50, 100):
        price = close[-1] + (i-49) * 5 + np.random.normal(0, 15, 1)[0]
        close.append(price)
    
    high = [p + np.random.uniform(5, 15, 1)[0] for p in close]
    low = [p - np.random.uniform(5, 15, 1)[0] for p in close]
    open_price = [(h + l) / 2 for h, l in zip(high, low)]
    
    # 成交量：震荡市成交量较小，趋势市成交量放大
    volume = []
    for i in range(100):
        if i < 50:
            # 震荡市成交量
            vol = 5000 + np.random.uniform(0, 2000, 1)[0]
        else:
            # 趋势市成交量放大
            vol = 10000 + (i-49) * 200 + np.random.uniform(0, 3000, 1)[0]
        volume.append(vol)
    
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

# 测试中国市场策略
def test_china_market_strategy():
    print("测试中国市场优化策略...")
    
    # 创建测试数据
    df = create_china_market_data()
    print(f"创建了 {len(df)} 条测试数据")
    print(f"价格范围: {df['close'].min():.2f} - {df['close'].max():.2f}")
    print(f"成交量范围: {df['volume'].min():.0f} - {df['volume'].max():.0f}")
    
    # 初始化交易系统
    system = TradingSystem(total_capital=100000, is_backtest=True, is_simulation=True)
    
    # 执行回测
    print("\n开始回测...")
    system.execute_backtest('600000', df, min_data_length=60, verbose=True)
    
    # 执行月度复盘
    print("\n回测完成，开始月度复盘...")
    system.monthly_review()

if __name__ == "__main__":
    test_china_market_strategy()
