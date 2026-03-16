import sqlite3
from app.core.security import get_password_hash

# 生成新的密码哈希
password = "Aimbobox00!?"
hashed_password = get_password_hash(password)
print(f"Password: {password}")
print(f"Hashed password: {hashed_password}")
print(f"Hash length: {len(hashed_password)}")

# 连接数据库并更新密码哈希
conn = sqlite3.connect('txquant.db')
c = conn.cursor()

# 执行更新
c.execute('UPDATE users SET password_hash = ? WHERE id = 1', [hashed_password])
conn.commit()

# 验证更新结果
c.execute('SELECT password_hash FROM users WHERE id = 1')
result = c.fetchone()
print(f"Updated hash: {result[0]}")
print(f"Updated hash length: {len(result[0])}")

conn.close()
print("Password updated successfully!")
