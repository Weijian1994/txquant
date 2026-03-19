import os
import sys

# 添加backend目录到Python搜索路径
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

# 强制使用测试数据库
os.environ["DATABASE_URL"] = "sqlite:///./test_txquant.db"

from app.db import engine, Base, get_db
from app.models import user, compliance, strategy, account, backtest, order, position, operation_log

# 创建所有表
Base.metadata.create_all(bind=engine)
print("数据库表创建成功")

# 检查用户表是否存在
from sqlalchemy import inspect
inspector = inspect(engine)
tables = inspector.get_table_names()
print(f"存在的表: {tables}")

# 检查用户表结构
if 'users' in tables:
    columns = inspector.get_columns('users')
    print("users表结构:")
    for column in columns:
        print(f"  {column['name']}: {column['type']}")

# 检查合规相关表
if 'compliance_future' in tables:
    columns = inspector.get_columns('compliance_future')
    print("compliance_future表结构:")
    for column in columns:
        print(f"  {column['name']}: {column['type']}")

if 'compliance_stock' in tables:
    columns = inspector.get_columns('compliance_stock')
    print("compliance_stock表结构:")
    for column in columns:
        print(f"  {column['name']}: {column['type']}")

print("数据库测试完成")
