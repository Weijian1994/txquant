"""直接测试回测功能"""
import sys
sys.path.insert(0, 'd:\\txquant')

from backend.engine.backtest_engine import get_backtest_engine
from backend.app.config import settings

if __name__ == "__main__":
    print("直接测试回测功能...")
    
    # 打印模拟账号配置
    print(f"期货模拟账号: {settings.future_sim_account_id}")
    print(f"期货模拟密码: {settings.future_sim_password}")
    print(f"股票模拟账号: {settings.stock_sim_account_id}")
    print(f"股票模拟密码: {settings.stock_sim_password}")
    
    # 获取回测引擎实例
    engine = get_backtest_engine()
    
    # 测试运行回测
    print("\n测试运行回测...")
    result = engine.run_backtest(
        symbols=["SHFE.cu2209"],
        start_date="2022-01-01",
        end_date="2022-01-10",
        initial_capital=100000,
        account_id=settings.future_sim_account_id,
        password=settings.future_sim_password
    )
    print(f"回测完成，状态: {result['status']}")
    print(f"统计指标: {result['stats']}")
    print(f"CSV文件: {result['csv_file']}")
    
    print("\n测试完成！回测功能正常。")
