import os
import sys

# 添加backend目录到Python搜索路径
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

# 强制使用测试数据库
os.environ["DATABASE_URL"] = "sqlite:///./test_txquant.db"

from app.db import SessionLocal
from app.models.user import User
from app.core.security import get_password_hash

# 创建数据库会话
db = SessionLocal()
try:
    # 检查是否已存在用户
    existing_user = db.query(User).first()
    if existing_user:
        print(f"用户已存在: {existing_user.username}")
    else:
        # 创建测试用户
        test_user = User(
            username="alex",
            password_hash=get_password_hash("123456")
        )
        db.add(test_user)
        db.commit()
        db.refresh(test_user)
        print(f"测试用户创建成功: {test_user.username}")
finally:
    db.close()

print("用户创建完成")
