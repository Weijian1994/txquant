#!/usr/bin/env python3
"""
测试多品种选择功能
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


def test_multi_stock_symbols():
    """测试多股票品种选择功能"""
    print("=" * 60)
    print("测试多股票品种选择功能")
    print("=" * 60)
    
    # 生成测试数据
    stock_symbols = ['600000', '000001', '300001']
    stock_data = {}
    
    for symbol in stock_symbols:
        df = generate_test_data(base_price=10 + int(symbol[-2:])/10)
        stock_data[symbol] = df
        print(f"生成了 {len(df)} 根K线数据 for {symbol}")
    
    # 测试多股票回测
    print("\n测试多股票回测:")
    print("-" * 40)
    
    total_trades = 0
    
    for symbol in stock_symbols:
        print(f"\n回测股票: {symbol}")
        print("-" * 20)
        
        # 初始化股票交易系统
        stock_system = StockTradingSystem(total_capital=100000, is_backtest=True)
        
        # 执行回测
        stock_system.execute_backtest(symbol, stock_data[symbol], min_data_length=30)
        
        # 检查交易记录
        stock_trades = stock_system.executor.trade_log
        trade_count = len(stock_trades)
        total_trades += trade_count
        
        print(f"交易次数: {trade_count}")
        
        if stock_trades:
            trade = stock_trades[0]
            print(f"  方向: {trade['direction']}")
            print(f"  入场价: {trade['entry_price']:.2f}")
            print(f"  仓位: {trade['position_size']}股")
            print(f"  入场手续费: {trade['entry_fee']:.2f}")
    
    print(f"\n总交易次数: {total_trades}")
    print("\n" + "=" * 60)
    print("多股票品种选择功能测试完成")
    print("=" * 60)


def test_multi_future_symbols():
    """测试多期货品种选择功能"""
    print("\n" + "=" * 60)
    print("测试多期货品种选择功能")
    print("=" * 60)
    
    # 生成测试数据
    future_symbols = ['rb2605', 'cu2605', 'ag2605']
    future_data = {}
    
    for symbol in future_symbols:
        df = generate_test_data(base_price=3000 + int(symbol[2:4])*100)
        future_data[symbol] = df
        print(f"生成了 {len(df)} 根K线数据 for {symbol}")
    
    # 测试多期货回测
    print("\n测试多期货回测:")
    print("-" * 40)
    
    total_trades = 0
    
    for symbol in future_symbols:
        print(f"\n回测期货: {symbol}")
        print("-" * 20)
        
        # 初始化期货交易系统
        future_system = TradingSystem(total_capital=100000, is_backtest=True)
        
        # 执行回测
        future_system.execute_backtest(symbol, future_data[symbol], min_data_length=30)
        
        # 检查交易记录
        future_trades = future_system.executor.trade_log
        trade_count = len(future_trades)
        total_trades += trade_count
        
        print(f"交易次数: {trade_count}")
        
        if future_trades:
            trade = future_trades[0]
            print(f"  方向: {trade['direction']}")
            print(f"  入场价: {trade['entry_price']:.2f}")
            print(f"  仓位: {trade['position_size']:.2f}手")
            print(f"  入场手续费: {trade['entry_fee']:.2f}")
    
    print(f"\n总交易次数: {total_trades}")
    print("\n" + "=" * 60)
    print("多期货品种选择功能测试完成")
    print("=" * 60)


if __name__ == "__main__":
    test_multi_stock_symbols()
    test_multi_future_symbols()
