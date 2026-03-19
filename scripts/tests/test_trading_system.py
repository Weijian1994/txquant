"""
交易系统单元测试
"""

import sys
import os

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytest
from strategy.trading_system import (
    MarketStageDiagnoser, BreakoutPullbackDetector, TradingSystem,
    MarketStage, TrendDirection, TradingSignal
)


def test_market_stage_diagnoser():
    """测试市场阶段诊断器"""
    # 创建模拟数据
    dates = pd.date_range(start='2025-01-01', end='2025-02-01', freq='15min')
    np.random.seed(42)
    
    # 生成上涨趋势数据
    trend = np.linspace(3500, 3700, len(dates))
    noise = np.random.normal(0, 10, len(dates))
    close = trend + noise
    high = close + np.abs(np.random.normal(5, 2, len(dates)))
    low = close - np.abs(np.random.normal(5, 2, len(dates)))
    open_price = low + (high - low) * np.random.random(len(dates))
    volume = np.random.randint(1000, 10000, len(dates))
    
    df = pd.DataFrame({
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    }, index=dates)
    
    # 初始化诊断器
    diagnoser = MarketStageDiagnoser()
    
    # 诊断市场阶段
    diagnosis = diagnoser.diagnose(df)
    
    # 验证诊断结果
    assert diagnosis.stage in [MarketStage.TRENDING, MarketStage.RANGING, MarketStage.TURNING]
    assert diagnosis.direction in [TrendDirection.UP, TrendDirection.DOWN, TrendDirection.SIDEWAYS]
    assert 0 <= diagnosis.strength <= 10
    assert 0 <= diagnosis.confidence <= 1
    assert 'support' in diagnosis.key_levels
    assert 'resistance' in diagnosis.key_levels
    assert 'current_price' in diagnosis.key_levels
    
    print("✅ 市场阶段诊断器测试通过")


def test_breakout_pullback_detector():
    """测试突破回踩信号检测器"""
    # 创建模拟数据
    dates = pd.date_range(start='2025-01-01', end='2025-02-01', freq='15min')
    np.random.seed(42)
    
    # 生成上涨趋势数据
    trend = np.linspace(3500, 3700, len(dates))
    noise = np.random.normal(0, 10, len(dates))
    close = trend + noise
    # 最后几根K线突破阻力位
    close[-10:] = close[-10:] * 1.05
    high = close + np.abs(np.random.normal(5, 2, len(dates)))
    low = close - np.abs(np.random.normal(5, 2, len(dates)))
    open_price = low + (high - low) * np.random.random(len(dates))
    volume = np.random.randint(1000, 10000, len(dates))
    # 突破时放量
    volume[-10:] = volume[-10:] * 1.5
    
    df = pd.DataFrame({
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    }, index=dates)
    
    # 初始化诊断器和信号检测器
    diagnoser = MarketStageDiagnoser()
    detector = BreakoutPullbackDetector()
    
    # 诊断市场阶段
    diagnosis = diagnoser.diagnose(df)
    
    # 检测信号
    signals = detector.detect_signals(df, diagnosis)
    
    # 验证信号
    for signal in signals:
        assert isinstance(signal, TradingSignal)
        assert signal.direction in ['BUY', 'SELL']
        assert signal.entry_price > 0
        assert signal.stop_loss > 0
        assert signal.take_profit > 0
        assert signal.confidence > 0
    
    print(f"✅ 突破回踩信号检测器测试通过，检测到 {len(signals)} 个信号")


def test_trading_system():
    """测试交易系统"""
    # 创建模拟数据
    dates = pd.date_range(start='2025-01-01', end='2025-02-01', freq='15min')
    np.random.seed(42)
    
    # 生成上涨趋势数据
    trend = np.linspace(3500, 3700, len(dates))
    noise = np.random.normal(0, 10, len(dates))
    close = trend + noise
    high = close + np.abs(np.random.normal(5, 2, len(dates)))
    low = close - np.abs(np.random.normal(5, 2, len(dates)))
    open_price = low + (high - low) * np.random.random(len(dates))
    volume = np.random.randint(1000, 10000, len(dates))
    
    df = pd.DataFrame({
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    }, index=dates)
    
    # 初始化交易系统
    system = TradingSystem(total_capital=100000, is_backtest=True)
    
    # 执行策略
    system.execute_strategy('SHFE.rb2501', df)
    
    # 验证交易记录
    assert isinstance(system.executor.trade_log, list)
    
    # 执行回测
    system.execute_backtest('SHFE.rb2501', df, min_data_length=60, verbose=False)
    
    # 验证回测结果
    assert isinstance(system.executor.trade_log, list)
    
    print(f"✅ 交易系统测试通过，总交易次数: {len(system.executor.trade_log)}")


def test_error_handling():
    """测试错误处理机制"""
    # 初始化交易系统
    system = TradingSystem(total_capital=100000)
    
    # 测试execute_trade方法的错误处理
    try:
        # 传递无效的信号
        result = system.executor.execute_trade(None, None)
        assert result['status'] == 'error'
    except Exception as e:
        assert False, f"execute_trade方法应该捕获异常，但抛出了: {e}"
    
    # 测试monitor_and_close方法的错误处理
    try:
        # 传递无效的参数
        result = system.executor.monitor_and_close(None, None)
        assert isinstance(result, list)
    except Exception as e:
        assert False, f"monitor_and_close方法应该捕获异常，但抛出了: {e}"
    
    print("✅ 错误处理机制测试通过")


if __name__ == "__main__":
    print("开始运行交易系统单元测试...")
    test_market_stage_diagnoser()
    test_breakout_pullback_detector()
    test_trading_system()
    test_error_handling()
    print("所有测试通过！")
