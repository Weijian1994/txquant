import sqlite3

# 连接到SQLite数据库
conn = sqlite3.connect('txquant.db')
cursor = conn.cursor()

# 检查users表是否存在notification_settings字段
try:
    cursor.execute("ALTER TABLE users ADD COLUMN notification_settings TEXT")
    print("Successfully added notification_settings column to users table")
    conn.commit()
except sqlite3.OperationalError as e:
    if "duplicate column name" in str(e):
        print("notification_settings column already exists")
    else:
        print(f"Error: {e}")

# 关闭连接
conn.close()