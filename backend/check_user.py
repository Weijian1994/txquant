import os
import sys

# 添加backend目录到Python搜索路径
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

# 强制使用测试数据库
os.environ["DATABASE_URL"] = "sqlite:///./test_txquant.db"

from app.db import SessionLocal
from app.models.user import User
from app.core.security import verify_password

# 创建数据库会话
db = SessionLocal()
try:
    # 获取用户
    user = db.query(User).filter(User.username == "alex").first()
    if user:
        print(f"用户: {user.username}")
        print(f"密码哈希: {user.password_hash}")
        # 验证密码
        is_valid = verify_password("123456", user.password_hash)
        print(f"密码验证结果: {is_valid}")
    else:
        print("用户不存在")
finally:
    db.close()

print("用户检查完成")
