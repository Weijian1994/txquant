"""测试配置文件加载"""
import sys
sys.path.insert(0, 'd:\\txquant')

from backend.app.config import settings

if __name__ == "__main__":
    print("测试配置文件加载...")
    
    # 打印所有配置
    print(f"数据库连接: {settings.database_url}")
    print(f"初始用户名: {settings.initial_username}")
    print(f"初始密码: {settings.initial_password}")
    print(f"期货模拟账号: {settings.future_sim_account_id}")
    print(f"期货模拟密码: {settings.future_sim_password}")
    print(f"股票模拟账号: {settings.stock_sim_account_id}")
    print(f"股票模拟密码: {settings.stock_sim_password}")
    
    print("\n配置文件加载成功！")
