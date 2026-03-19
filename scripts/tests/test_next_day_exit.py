"""
测试次日卖出功能
"""

import sys
import os

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from strategy.trading_system import TradingSystem


def test_next_day_exit():
    """测试次日卖出功能"""
    print("=" * 60)
    print("测试次日卖出功能")
    print("=" * 60)
    
    # 创建模拟数据，包含三天的数据
    dates = []
    # 第一天的数据（9:00-15:00）
    for hour in range(9, 15):
        for minute in [0, 15, 30, 45]:
            dates.append(datetime(2025, 1, 6, hour, minute))
    # 第二天的数据（9:00-15:00）
    for hour in range(9, 15):
        for minute in [0, 15, 30, 45]:
            dates.append(datetime(2025, 1, 7, hour, minute))
    # 第三天的数据（9:00-15:00）
    for hour in range(9, 15):
        for minute in [0, 15, 30, 45]:
            dates.append(datetime(2025, 1, 8, hour, minute))
    # 第四天的数据（9:00-15:00）
    for hour in range(9, 15):
        for minute in [0, 15, 30, 45]:
            dates.append(datetime(2025, 1, 9, hour, minute))
    
    # 生成模拟价格数据，强趋势上涨，最后突破阻力位
    np.random.seed(42)
    # 更明显的上升趋势
    trend = np.linspace(3500, 3850, len(dates))  # 提高最终价格
    # 较小的噪音，使趋势更明显
    noise = np.random.normal(0, 5, len(dates))
    close = trend + noise
    # 最后几根K线的价格突破阻力位
    close[-10:] = close[-10:] * 1.05  # 最后10根K线价格上涨5%
    high = close + np.abs(np.random.normal(3, 1, len(dates)))
    low = close - np.abs(np.random.normal(3, 1, len(dates)))
    open_price = low + (high - low) * np.random.random(len(dates))
    # 成交量逐渐放大，特别是在突破时
    volume = np.linspace(10000, 30000, len(dates)) + np.random.randint(-2000, 2000, len(dates))
    # 突破时成交量放大
    volume[-10:] = volume[-10:] * 1.5  # 最后10根K线成交量放大50%
    
    df = pd.DataFrame({
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    }, index=dates)
    
    print(f"生成数据: {len(df)} 根K线")
    print(f"时间范围: {df.index[0]} 到 {df.index[-1]}")
    print()
    
    # 初始化交易系统
    system = TradingSystem(total_capital=100000, is_backtest=True)
    
    # 直接测试次日卖出功能，绕过信号检测
    print("\n直接测试次日卖出功能：")
    
    # 创建一个模拟的交易信号
    from strategy.trading_system import TradingSignal, MarketStage
    
    # 取最后一天的数据进行诊断
    last_df = df.iloc[-60:]
    diagnosis = system.diagnoser.diagnose(last_df)
    
    # 创建交易信号
    signal = TradingSignal(
        symbol="SHFE.rb2501",
        direction='BUY',
        entry_price=last_df['close'].iloc[-1],
        stop_loss=last_df['close'].iloc[-1] - 50,
        take_profit=last_df['close'].iloc[-1] + 100,
        risk_reward_ratio=2.0,
        confidence=0.8,
        market_stage=MarketStage.TRENDING,
        signal_type='突破回踩'
    )
    
    # 执行交易
    result = system.executor.execute_trade(signal, diagnosis)
    if result["status"] == "executed":
        print(f"✅ 交易已执行，入场价格: {result['trade_record']['entry_price']:.2f}")
        print(f"入场日期: {result['trade_record']['entry_date']}")
    else:
        print(f"❌ 交易被拒绝: {result['reason']}")
    
    # 模拟次日平仓
    print("\n模拟次日平仓：")
    # 获取第二天的价格
    next_day_price = last_df['close'].iloc[-1] + 20  # 假设第二天价格上涨
    # 手动设置入场日期为前一天
    system.executor.trade_entry_dates["SHFE.rb2501"] = datetime(2025, 1, 8).date()
    # 模拟当前日期为第二天
    from datetime import date
    current_date = date(2025, 1, 9)
    # 执行平仓
    closed_trades = system.executor.monitor_and_close(next_day_price, "SHFE.rb2501", current_date)
    for trade in closed_trades:
        print(f"🔴 平仓 | 方向: {trade['direction']} | 入场价格: {trade['entry_price']:.2f} | 出场价格: {trade['exit_price']:.2f} | 盈亏: ¥{trade['pnl']:.2f} | 原因: {trade['exit_reason']}")
    
    # 分析回测结果
    print("分析回测结果:")
    print(f"总交易次数: {len(system.executor.trade_log)}")
    
    # 检查是否有交易
    if system.executor.trade_log:
        print("\n交易详情:")
        for i, trade in enumerate(system.executor.trade_log, 1):
            print(f"\n交易 {i}:")
            print(f"  方向: {trade['direction']}")
            print(f"  入场时间: {trade['timestamp']}")
            print(f"  入场价格: {trade['entry_price']:.2f}")
            print(f"  出场时间: {trade.get('exit_time', '未平仓')}")
            print(f"  出场价格: {trade.get('exit_price', 'N/A'):.2f}")
            print(f"  盈亏: {trade.get('pnl', 'N/A'):.2f}")
            print(f"  出场原因: {trade.get('exit_reason', 'N/A')}")
    else:
        print("未生成交易信号")
    
    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)


if __name__ == "__main__":
    test_next_day_exit()
