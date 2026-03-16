from app.core.security import get_password_hash

# 生成密码哈希
password = "test123"
hashed_password = get_password_hash(password)
print(f"Password: {password}")
print(f"Hashed password: {hashed_password}")
