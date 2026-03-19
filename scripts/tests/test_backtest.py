"""测试回测引擎是否需要账号密码"""
import sys
sys.path.insert(0, 'd:\\txquant')

from backend.engine.backtest_engine import get_backtest_engine

if __name__ == "__main__":
    print("测试回测引擎是否需要账号密码...")
    
    # 获取回测引擎实例
    engine = get_backtest_engine()
    
    # 测试获取期货数据
    print("\n测试获取期货数据...")
    future_df = engine.get_future_data("SHFE.cu2209", "2022-01-01", "2022-01-10")
    print(f"期货数据获取成功，行数: {len(future_df)}")
    print(future_df.head())
    
    # 测试获取股票数据
    print("\n测试获取股票数据...")
    stock_df = engine.get_stock_data("600000", "2022-01-01", "2022-01-10")
    print(f"股票数据获取成功，行数: {len(stock_df)}")
    print(stock_df.head())
    
    # 测试运行回测
    print("\n测试运行回测...")
    result = engine.run_backtest(
        symbols=["600000"],
        start_date="2022-01-01",
        end_date="2022-01-10",
        initial_capital=100000
    )
    print(f"回测完成，状态: {result['status']}")
    print(f"统计指标: {result['stats']}")
    print(f"CSV文件: {result['csv_file']}")
    
    print("\n测试完成！回测引擎不需要账号密码即可获取历史数据。")
