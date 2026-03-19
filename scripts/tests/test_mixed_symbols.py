#!/usr/bin/env python3
"""
测试期货和股票混搭功能
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from strategy.trading_system import StockTradingSystem, TradingSystem


def generate_test_data(days=30, freq='D', base_price=10):
    """生成测试数据"""
    start = datetime.now() - timedelta(days=days)
    dates = pd.date_range(start=start, end=datetime.now(), freq=freq)
    
    # 生成模拟价格数据，基于随机游走
    np.random.seed(42)
    prices = [base_price]
    for _ in range(len(dates) - 1):
        change = np.random.normal(0, 0.02)
        new_price = prices[-1] * (1 + change)
        prices.append(new_price)
    
    # 生成OHLC数据
    opens = prices[:-1] + [prices[0]]
    closes = prices
    highs = [max(o, c) * (1 + np.random.uniform(0, 0.01)) for o, c in zip(opens, closes)]
    lows = [min(o, c) * (1 - np.random.uniform(0, 0.01)) for o, c in zip(opens, closes)]
    volumes = np.random.randint(100000, 1000000, len(dates))
    
    df = pd.DataFrame({
        'datetime': dates,
        'open': opens,
        'high': highs,
        'low': lows,
        'close': closes,
        'volume': volumes
    })
    df.set_index('datetime', inplace=True)
    return df


def test_mixed_symbols():
    """测试期货和股票混搭功能"""
    print("=" * 60)
    print("测试期货和股票混搭功能")
    print("=" * 60)
    
    # 混合品种列表
    mixed_symbols = [
        ('stock', '600000'),  # 股票
        ('future', 'rb2605'),  # 期货
        ('stock', '000001'),  # 股票
        ('future', 'cu2605')   # 期货
    ]
    
    # 生成测试数据
    data = {}
    for symbol_type, symbol in mixed_symbols:
        if symbol_type == 'stock':
            df = generate_test_data(base_price=10 + int(symbol[-2:])/10)
        else:  # future
            df = generate_test_data(base_price=3000 + int(symbol[2:4])*100)
        data[(symbol_type, symbol)] = df
        print(f"生成了 {len(df)} 根K线数据 for {symbol_type}:{symbol}")
    
    # 测试混合品种回测
    print("\n测试混合品种回测:")
    print("-" * 40)
    
    total_trades = 0
    
    for symbol_type, symbol in mixed_symbols:
        print(f"\n回测 {symbol_type}: {symbol}")
        print("-" * 20)
        
        # 根据品种类型选择交易系统
        if symbol_type == 'stock':
            system = StockTradingSystem(total_capital=100000, is_backtest=True)
        else:
            system = TradingSystem(total_capital=100000, is_backtest=True)
        
        # 执行回测
        system.execute_backtest(symbol, data[(symbol_type, symbol)], min_data_length=30)
        
        # 检查交易记录
        trades = system.executor.trade_log
        trade_count = len(trades)
        total_trades += trade_count
        
        print(f"交易次数: {trade_count}")
        
        if trades:
            trade = trades[0]
            print(f"  方向: {trade['direction']}")
            print(f"  入场价: {trade['entry_price']:.2f}")
            if symbol_type == 'stock':
                print(f"  仓位: {trade['position_size']}股")
            else:
                print(f"  仓位: {trade['position_size']:.2f}手")
            print(f"  入场手续费: {trade['entry_fee']:.2f}")
            print(f"  策略名称: {trade['strategy_name']}")
            print(f"  委托备注: {trade['order_remark']}")
    
    print(f"\n总交易次数: {total_trades}")
    print("\n" + "=" * 60)
    print("期货和股票混搭功能测试完成")
    print("=" * 60)


if __name__ == "__main__":
    test_mixed_symbols()
