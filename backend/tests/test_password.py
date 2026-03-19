import os
import sys

# 添加backend目录到Python搜索路径
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.core.security import get_password_hash, verify_password

# 测试密码哈希和验证
password = "123456"
hashed_password = get_password_hash(password)
print(f"原密码: {password}")
print(f"哈希密码: {hashed_password}")

# 验证密码
is_valid = verify_password(password, hashed_password)
print(f"密码验证结果: {is_valid}")

# 验证错误密码
is_valid_wrong = verify_password("wrong12", hashed_password)
print(f"错误密码验证结果: {is_valid_wrong}")

print("密码测试完成")
