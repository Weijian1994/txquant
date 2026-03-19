"""
测试回测引擎是否能正常工作并产生成交记录
"""
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.engine.backtest_engine import get_backtest_engine

def test_backtest():
    """测试回测功能"""
    print("=" * 60)
    print("测试回测引擎")
    print("=" * 60)
    
    # 获取回测引擎
    engine = get_backtest_engine()
    
    # 运行回测
    result = engine.run_backtest(
        symbols=["rb2605"],
        start_date="2025-01-01",
        end_date="2025-01-10",  # 缩短时间范围，加快测试
        initial_capital=100000,
        account_id="",
        password=""
    )
    
    # 打印结果
    print("\n" + "=" * 60)
    print("回测结果")
    print("=" * 60)
    print(f"状态: {result['status']}")
    print(f"总交易次数: {result['stats']['total_trades']}")
    print(f"总盈亏: ¥{result['stats']['total_pnl']:.2f}")
    
    # 获取第一个品种的交易记录
    all_trades = []
    for symbol, symbol_result in result['results'].items():
        if symbol_result['status'] == 'completed':
            all_trades.extend(symbol_result['trades'])
    
    if all_trades:
        print(f"\n总交易记录数: {len(all_trades)}")
        print("\n交易记录示例（前10条）:")
        for i, trade in enumerate(all_trades[:10]):
            print(f"  {i+1}. {trade['direction']} @ {trade['entry_price']:.2f} | {trade['timestamp']}")
    else:
        print("\n⚠️  没有产生任何交易记录！")
    
    return result

if __name__ == "__main__":
    test_backtest()
