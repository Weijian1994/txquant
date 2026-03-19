import os
import sys

# 添加backend目录到Python搜索路径
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

# 强制使用生产数据库（默认配置）
os.environ["DATABASE_URL"] = "sqlite:///./txquant.db"

from app.db import engine
from sqlalchemy import inspect

# 检查operation_logs表结构
inspector = inspect(engine)
tables = inspector.get_table_names()

if 'operation_logs' in tables:
    columns = inspector.get_columns('operation_logs')
    print("operation_logs表结构:")
    for column in columns:
        print(f"  {column['name']}: {column['type']}")
else:
    print("operation_logs表不存在")

print("表结构检查完成")
