"""测试回测引擎使用账号密码获取真实数据"""
import sys
sys.path.insert(0, 'd:\\txquant')

from backend.engine.backtest_engine import get_backtest_engine

if __name__ == "__main__":
    print("测试回测引擎使用账号密码获取真实数据...")
    
    # 获取回测引擎实例
    engine = get_backtest_engine()
    
    # 测试获取期货数据（使用账号密码）
    print("\n测试使用账号密码获取期货数据...")
    # 这里使用测试账号，实际使用时会从数据库获取
    account_id = ""  # 请输入快期账号
    password = ""    # 请输入快期密码
    
    future_df = engine.get_future_data("SHFE.cu2209", "2022-01-01", "2022-01-10", account_id, password)
    print(f"期货数据获取成功，行数: {len(future_df)}")
    print(future_df.head())
    
    print("\n测试完成！回测引擎现在可以使用账号密码获取真实数据。")
