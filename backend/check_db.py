import sqlite3

# 连接到SQLite数据库
conn = sqlite3.connect('db.sqlite3')
cursor = conn.cursor()

# 查看users表的结构
print("Users table schema:")
cursor.execute("PRAGMA table_info(users)")
columns = cursor.fetchall()
for column in columns:
    print(column)

# 关闭连接
conn.close()