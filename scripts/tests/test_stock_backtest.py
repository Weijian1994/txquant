#!/usr/bin/env python3
"""
测试股票回测功能
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from strategy.trading_system import StockTradingSystem, format_stock_symbol


def generate_stock_test_data(days=30, freq='D'):
    """生成股票测试数据"""
    start = datetime.now() - timedelta(days=days)
    dates = pd.date_range(start=start, end=datetime.now(), freq=freq)
    
    # 生成模拟价格数据，基于随机游走
    np.random.seed(42)
    base_price = 10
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


def test_stock_backtest():
    """测试股票回测功能"""
    print("=" * 60)
    print("测试股票回测功能")
    print("=" * 60)
    
    # 生成测试数据
    df = generate_stock_test_data()
    print(f"生成了 {len(df)} 根股票K线数据")
    print(f"数据时间范围: {df.index[0]} 到 {df.index[-1]}")
    print(f"初始价格: {df['close'].iloc[0]:.2f}")
    print(f"结束价格: {df['close'].iloc[-1]:.2f}")
    
    # 测试股票代码格式化
    test_symbols = ['600000', '000001', '300001', '830881']
    print("\n测试股票代码格式化:")
    for symbol in test_symbols:
        formatted_symbol = format_stock_symbol(symbol)
        print(f"  {symbol} -> {formatted_symbol}")
    
    # 测试股票回测
    print("\n测试股票回测:")
    print("-" * 40)
    
    # 初始化股票交易系统
    stock_system = StockTradingSystem(total_capital=100000, is_backtest=True)
    
    # 执行回测
    stock_symbol = '600000'
    stock_system.execute_backtest(stock_symbol, df, min_data_length=30)
    
    # 检查交易记录
    stock_trades = stock_system.executor.trade_log
    print(f"\n股票交易次数: {len(stock_trades)}")
    
    if stock_trades:
        print("\n交易记录示例:")
        for i, trade in enumerate(stock_trades[:3], 1):
            print(f"\n交易 {i}:")
            print(f"  时间: {trade['timestamp']}")
            print(f"  股票: {trade['symbol']}")
            print(f"  方向: {trade['direction']}")
            print(f"  入场价: {trade['entry_price']:.2f}")
            print(f"  仓位: {trade['position_size']}股")
            print(f"  入场手续费: {trade['entry_fee']:.2f}")
            if 'exit_price' in trade:
                print(f"  出场价: {trade['exit_price']:.2f}")
                print(f"  盈亏: {trade['pnl']:.2f}")
                print(f"  总手续费: {trade['total_fee']:.2f}")
    
    # 测试xtquant字段
    print("\n测试xtquant字段:")
    if stock_trades:
        trade = stock_trades[0]
        print(f"  account: {trade.get('account')}")
        print(f"  price_type: {trade.get('price_type')}")
        print(f"  strategy_name: {trade.get('strategy_name')}")
        print(f"  order_remark: {trade.get('order_remark')}")
    
    print("\n" + "=" * 60)
    print("股票回测功能测试完成")
    print("=" * 60)


if __name__ == "__main__":
    test_stock_backtest()
