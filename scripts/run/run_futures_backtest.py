"""运行期货螺纹钢回测"""
import sys
sys.path.insert(0, 'd:\\txquant')

from backend.engine.backtest_engine import get_backtest_engine
from backend.app.config import settings
from datetime import datetime, timedelta

if __name__ == "__main__":
    print("运行期货螺纹钢回测...")
    
    # 计算最近三个月的日期
    end_date = datetime.now()
    start_date = end_date - timedelta(days=90)
    
    start_date_str = start_date.strftime("%Y-%m-%d")
    end_date_str = end_date.strftime("%Y-%m-%d")
    
    print(f"回测时间范围: {start_date_str} 到 {end_date_str}")
    print(f"使用期货模拟账号: {settings.future_sim_account_id}")
    
    # 获取回测引擎实例
    engine = get_backtest_engine()
    
    # 运行回测（螺纹钢主力合约）
    print("\n开始回测螺纹钢...")
    result = engine.run_backtest(
        symbols=["SHFE.rb2405"],  # 螺纹钢主力合约
        start_date=start_date_str,
        end_date=end_date_str,
        initial_capital=100000,
        account_id=settings.future_sim_account_id,
        password=settings.future_sim_password
    )
    
    print("\n回测结果:")
    print(f"状态: {result['status']}")
    print(f"统计指标: {result['stats']}")
    print(f"CSV文件: {result['csv_file']}")
    
    if result['status'] == 'completed':
        final_capital = result['stats'].get('final_capital', 100000)
        initial_capital = result['stats'].get('initial_capital', 100000)
        profit = final_capital - initial_capital
        profit_rate = (profit / initial_capital) * 100
        
        print(f"\n收益分析:")
        print(f"初始资金: {initial_capital:.2f}")
        print(f"最终资金: {final_capital:.2f}")
        print(f"总收益: {profit:.2f}")
        print(f"收益率: {profit_rate:.2f}%")
    
    print("\n回测完成！")
