#!/usr/bin/env python3
"""
测试手续费和滑点功能
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from strategy.trading_system import TradingSystem, StockTradingSystem


def generate_test_data(days=30, freq='15T'):
    """生成测试数据"""
    start = datetime.now() - timedelta(days=days)
    dates = pd.date_range(start=start, end=datetime.now(), freq=freq)
    
    # 生成模拟价格数据，基于随机游走
    np.random.seed(42)
    base_price = 3000
    prices = [base_price]
    for _ in range(len(dates) - 1):
        change = np.random.normal(0, 0.001)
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
    df.set_index('datetime', inplace=True)
    return df


def test_fees_slippage():
    """测试手续费和滑点功能"""
    print("=" * 60)
    print("测试手续费和滑点功能")
    print("=" * 60)
    
    # 生成测试数据
    df = generate_test_data()
    print(f"生成了 {len(df)} 根K线数据")
    
    # 测试期货交易系统
    print("\n1. 测试期货交易系统")
    print("-" * 40)
    
    # 启用回测模式（包含手续费和滑点）
    future_system = TradingSystem(total_capital=100000, is_backtest=True)
    future_system.execute_backtest('rb2605', df, min_data_length=60)
    
    # 检查交易记录
    future_trades = future_system.executor.trade_log
    print(f"期货交易次数: {len(future_trades)}")
    
    if future_trades:
        for i, trade in enumerate(future_trades[:3], 1):
            print(f"\n交易 {i}:")
            print(f"  方向: {trade['direction']}")
            print(f"  入场价: {trade['entry_price']:.2f}")
            print(f"  出场价: {trade.get('exit_price', '未平仓')}")
            print(f"  盈亏: {trade.get('pnl', '未平仓')}")
            print(f"  入场手续费: {trade.get('entry_fee', 0):.2f}")
            print(f"  出场手续费: {trade.get('exit_fee', 0):.2f}")
            print(f"  总手续费: {trade.get('total_fee', 0):.2f}")
    
    # 测试股票交易系统
    print("\n2. 测试股票交易系统")
    print("-" * 40)
    
    # 启用回测模式（包含手续费和滑点）
    stock_system = StockTradingSystem(total_capital=100000, is_backtest=True)
    stock_system.execute_backtest('600000', df, min_data_length=60)
    
    # 检查交易记录
    stock_trades = stock_system.executor.trade_log
    print(f"股票交易次数: {len(stock_trades)}")
    
    if stock_trades:
        for i, trade in enumerate(stock_trades[:3], 1):
            print(f"\n交易 {i}:")
            print(f"  方向: {trade['direction']}")
            print(f"  入场价: {trade['entry_price']:.2f}")
            print(f"  出场价: {trade.get('exit_price', '未平仓')}")
            print(f"  盈亏: {trade.get('pnl', '未平仓')}")
            print(f"  入场手续费: {trade.get('entry_fee', 0):.2f}")
            print(f"  出场手续费: {trade.get('exit_fee', 0):.2f}")
            print(f"  总手续费: {trade.get('total_fee', 0):.2f}")
    
    # 测试实盘模式（不包含手续费和滑点）
    print("\n3. 测试实盘模式（不包含手续费和滑点）")
    print("-" * 40)
    
    real_system = TradingSystem(total_capital=100000, is_backtest=False, is_simulation=False)
    real_system.execute_backtest('rb2605', df, min_data_length=60)
    
    # 检查交易记录
    real_trades = real_system.executor.trade_log
    print(f"实盘交易次数: {len(real_trades)}")
    
    if real_trades:
        for i, trade in enumerate(real_trades[:3], 1):
            print(f"\n交易 {i}:")
            print(f"  方向: {trade['direction']}")
            print(f"  入场价: {trade['entry_price']:.2f}")
            print(f"  入场手续费: {trade.get('entry_fee', 0):.2f}")
            print(f"  出场手续费: {trade.get('exit_fee', 0):.2f}")
            print(f"  总手续费: {trade.get('total_fee', 0):.2f}")
    
    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)


if __name__ == "__main__":
    test_fees_slippage()
