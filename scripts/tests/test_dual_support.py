#!/usr/bin/env python3
"""
测试系统同时支持股票和期货功能
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from strategy.trading_system import StockTradingSystem, TradingSystem, format_stock_symbol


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


def test_instrument_type_recognition():
    """测试品种类型识别"""
    print("=" * 60)
    print("测试品种类型识别")
    print("=" * 60)
    
    test_symbols = [
        ('600000', '股票'),
        ('000001', '股票'),
        ('300001', '股票'),
        ('830881', '股票'),
        ('600000.SH', '股票'),
        ('000001.SZ', '股票'),
        ('rb2605', '期货'),
        ('cu2605', '期货'),
        ('ag2605', '期货'),
        ('SHFE.rb2605', '期货')
    ]
    
    # 测试format_stock_symbol函数
    print("\n测试股票代码格式化:")
    for symbol, expected_type in test_symbols:
        formatted_symbol = format_stock_symbol(symbol)
        print(f"  {symbol} -> {formatted_symbol}")
    
    # 测试_get_instrument_type方法
    print("\n测试品种类型识别:")
    from strategy.trading_system import TradeExecutor
    from strategy.trading_system import DynamicPositionManager
    
    executor = TradeExecutor(DynamicPositionManager())
    
    for symbol, expected_type in test_symbols:
        instrument_type = executor._get_instrument_type(symbol)
        expected_instrument_type = 'stock' if expected_type == '股票' else 'futures'
        status = "✅" if instrument_type == expected_instrument_type else "❌"
        print(f"  {status} {symbol:<15} -> {instrument_type:<10} (预期: {expected_instrument_type})")
    
    print("\n" + "=" * 60)
    print("品种类型识别测试完成")
    print("=" * 60)


def test_fee_and_slippage():
    """测试手续费和滑点计算"""
    print("\n" + "=" * 60)
    print("测试手续费和滑点计算")
    print("=" * 60)
    
    from strategy.trading_system import TradeExecutor
    from strategy.trading_system import DynamicPositionManager
    
    # 测试股票
    print("\n测试股票:")
    stock_executor = TradeExecutor(DynamicPositionManager(), is_backtest=True)
    stock_instrument_type = 'stock'
    
    # 测试滑点
    stock_buy_price = stock_executor._apply_slippage(10.0, 'BUY', stock_instrument_type)
    stock_sell_price = stock_executor._apply_slippage(10.0, 'SELL', stock_instrument_type)
    print(f"  股票买入滑点: 10.0 -> {stock_buy_price:.4f}")
    print(f"  股票卖出滑点: 10.0 -> {stock_sell_price:.4f}")
    
    # 测试手续费
    stock_fee = stock_executor._calculate_fee('600000.SH', 10.0, 1000, stock_instrument_type)
    print(f"  股票手续费: ¥{stock_fee:.2f}")

    # 测试期货
    print("\n测试期货:")
    future_executor = TradeExecutor(DynamicPositionManager(), is_backtest=True)
    future_instrument_type = 'futures'

    # 测试滑点
    future_buy_price = future_executor._apply_slippage(3000.0, 'BUY', future_instrument_type)
    future_sell_price = future_executor._apply_slippage(3000.0, 'SELL', future_instrument_type)
    print(f"  期货买入滑点: 3000.0 -> {future_buy_price:.2f}")
    print(f"  期货卖出滑点: 3000.0 -> {future_sell_price:.2f}")

    # 测试手续费
    future_fee = future_executor._calculate_fee('rb2505', 3000.0, 1, future_instrument_type)
    print(f"  期货手续费: ¥{future_fee:.2f}")
    
    print("\n" + "=" * 60)
    print("手续费和滑点计算测试完成")
    print("=" * 60)


def test_position_calculation():
    """测试仓位计算"""
    print("\n" + "=" * 60)
    print("测试仓位计算")
    print("=" * 60)
    
    # 生成测试数据
    stock_df = generate_test_data(base_price=10)
    future_df = generate_test_data(base_price=3000)
    
    # 测试股票仓位
    print("\n测试股票仓位:")
    stock_system = StockTradingSystem(total_capital=100000, is_backtest=True)
    stock_system.execute_backtest('600000', stock_df, min_data_length=30)
    
    if stock_system.executor.trade_log:
        stock_trade = stock_system.executor.trade_log[0]
        print(f"  股票仓位: {stock_trade['position_size']}股")
        print(f"  类型: {type(stock_trade['position_size']).__name__}")
    
    # 测试期货仓位
    print("\n测试期货仓位:")
    future_system = TradingSystem(total_capital=100000, is_backtest=True)
    future_system.execute_backtest('rb2605', future_df, min_data_length=30)
    
    if future_system.executor.trade_log:
        future_trade = future_system.executor.trade_log[0]
        print(f"  期货仓位: {future_trade['position_size']:.2f}手")
        print(f"  类型: {type(future_trade['position_size']).__name__}")
    
    print("\n" + "=" * 60)
    print("仓位计算测试完成")
    print("=" * 60)


def test_mixed_backtest():
    """测试混合回测"""
    print("\n" + "=" * 60)
    print("测试混合回测")
    print("=" * 60)
    
    # 生成测试数据
    stock_df = generate_test_data(base_price=10)
    future_df = generate_test_data(base_price=3000)
    
    # 测试股票回测
    print("\n测试股票回测:")
    stock_system = StockTradingSystem(total_capital=100000, is_backtest=True)
    stock_system.execute_backtest('600000', stock_df, min_data_length=30)
    print(f"  股票交易次数: {len(stock_system.executor.trade_log)}")
    
    # 测试期货回测
    print("\n测试期货回测:")
    future_system = TradingSystem(total_capital=100000, is_backtest=True)
    future_system.execute_backtest('rb2605', future_df, min_data_length=30)
    print(f"  期货交易次数: {len(future_system.executor.trade_log)}")
    
    print("\n" + "=" * 60)
    print("混合回测测试完成")
    print("=" * 60)


if __name__ == "__main__":
    test_instrument_type_recognition()
    test_fee_and_slippage()
    test_position_calculation()
    test_mixed_backtest()
