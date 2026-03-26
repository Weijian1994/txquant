import pandas as pd
import numpy as np
import sys
import os

# 获取当前脚本的绝对路径
current_script_path = os.path.abspath(__file__)
print(f"当前脚本路径: {current_script_path}")

# 计算项目根目录的绝对路径
project_root = os.path.dirname(os.path.dirname(os.path.dirname(current_script_path)))
print(f"项目根目录: {project_root}")

# 添加项目根目录到Python路径
sys.path.insert(0, project_root)

# 打印Python路径，检查是否包含项目根目录
print("Python路径:")
for path in sys.path:
    print(f"  {path}")

# 尝试导入strategy模块
try:
    from strategy.trading_system import TradingSystem
    print("导入成功!")
except ImportError as e:
    print(f"导入失败: {e}")
    # 检查strategy目录是否存在
    strategy_path = os.path.join(project_root, 'strategy')
    print(f"Strategy目录是否存在: {os.path.exists(strategy_path)}")
    if os.path.exists(strategy_path):
        print("Strategy目录内容:")
        for file in os.listdir(strategy_path):
            print(f"  {file}")
    sys.exit(1)

# 创建测试数据
def create_test_data():
    # 创建100条K线数据
    dates = pd.date_range('2024-01-01', periods=100, freq='15T')
    
    # 创建一个明显的上涨趋势
    close = np.linspace(5000, 5800, 95)
    # 最后5根K线突破上涨，明显突破阻力位
    close = np.concatenate([close, np.linspace(5800, 6500, 5)])
    # 添加一些随机波动
    close += np.random.normal(0, 5, 100)  # 较小的波动
    
    high = close + np.random.uniform(10, 20, 100)
    low = close - np.random.uniform(10, 20, 100)
    open_price = (high + low) / 2
    
    # 成交量逐渐放大，最后5根K线放量
    volume = np.linspace(2000, 8000, 95) + np.random.uniform(0, 1000, 95)
    volume = np.concatenate([volume, np.linspace(8000, 25000, 5) + np.random.uniform(0, 2000, 5)])
    
    df = pd.DataFrame({
        'datetime': dates,
        'open': open_price,
        'high': high,
        'low': low,
        'close': close,
        'volume': volume
    })
    
    return df

# 测试TradingSystem
def test_trading_system():
    print("测试TradingSystem...")
    
    # 创建测试数据
    df = create_test_data()
    print(f"创建了 {len(df)} 条测试数据")
    print(f"价格范围: {df['close'].min():.2f} - {df['close'].max():.2f}")
    
    # 初始化交易系统
    system = TradingSystem(total_capital=100000, is_simulation=True)
    
    # 手动诊断市场阶段
    diagnosis = system.diagnoser.diagnose(df)
    print(f"\n市场诊断结果:")
    print(f"  阶段: {diagnosis.stage.value}")
    print(f"  角色: {diagnosis.role.value}")
    print(f"  强度: {diagnosis.strength:.1f}/10")
    print(f"  方向: {diagnosis.direction.value}")
    print(f"  置信度: {diagnosis.confidence:.1%}")
    print(f"  支撑: {diagnosis.key_levels['support']:.2f}")
    print(f"  阻力: {diagnosis.key_levels['resistance']:.2f}")
    print(f"  当前价格: {diagnosis.key_levels['current_price']:.2f}")
    
    # 手动检测信号
    signals = system.signal_detector.detect_signals(df, diagnosis)
    print(f"\n信号检测器结果:")
    print(f"  检测到 {len(signals)} 个信号")
    
    # 执行策略
    signals = system.execute_strategy('rb2605', df)
    
    print(f"\n策略执行结果:")
    print(f"  检测到 {len(signals)} 个交易信号")
    
    for i, signal in enumerate(signals, 1):
        print(f"\n信号 {i}:")
        print(f"  方向: {signal.direction}")
        print(f"  信号类型: {signal.signal_type}")
        print(f"  入场价格: {signal.entry_price:.2f}")
        print(f"  止损价格: {signal.stop_loss:.2f}")
        print(f"  止盈价格: {signal.take_profit:.2f}")
        print(f"  盈亏比: {signal.risk_reward_ratio:.2f}")
        print(f"  置信度: {signal.confidence:.2%}")
        print(f"  市场阶段: {signal.market_stage.value}")

if __name__ == "__main__":
    test_trading_system()
