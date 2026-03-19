import pandas as pd
import numpy as np

# 测试MA交叉策略
def test_ma_strategy():
    print("测试MA交叉策略...")
    
    # 创建100条K线数据
    dates = pd.date_range('2024-01-01', periods=100, freq='15T')
    
    # 创建一个先下跌后快速上涨的趋势，确保出现MA5金叉MA20
    # 前70根K线缓慢下跌
    close1 = np.linspace(5500, 5100, 70)
    # 后30根K线快速上涨
    close2 = np.linspace(5100, 5600, 30)
    close = np.concatenate([close1, close2])
    # 添加一些随机波动
    close += np.random.normal(0, 5, 100)
    
    high = close + np.random.uniform(5, 15, 100)
    low = close - np.random.uniform(5, 15, 100)
    open_price = (high + low) / 2
    volume = np.random.uniform(1000, 5000, 100)
    
    df = pd.DataFrame({
        'datetime': dates,
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    })
    
    print(f"创建了 {len(df)} 条测试数据")
    print(f"价格范围: {df['close'].min():.2f} - {df['close'].max():.2f}")
    
    # 计算MA5和MA20
    df['ma5'] = df['close'].rolling(window=5).mean()
    df['ma20'] = df['close'].rolling(window=20).mean()
    
    # 检查金叉信号
    current_ma5 = df['ma5'].iloc[-1]
    current_ma20 = df['ma20'].iloc[-1]
    prev_ma5 = df['ma5'].iloc[-2]
    prev_ma20 = df['ma20'].iloc[-2]
    
    print(f"\nMA5: {current_ma5:.2f}, MA20: {current_ma20:.2f}")
    print(f"前一期MA5: {prev_ma5:.2f}, 前一期MA20: {prev_ma20:.2f}")
    
    if current_ma5 > current_ma20 and prev_ma5 <= prev_ma20:
        print("\n✅ 金叉信号！可以开多仓")
    else:
        print("\n❌ 没有金叉信号")

if __name__ == "__main__":
    test_ma_strategy()
