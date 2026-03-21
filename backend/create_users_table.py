import sqlite3

# 连接到SQLite数据库
conn = sqlite3.connect('txquant.db')
cursor = conn.cursor()

# 检查users表是否存在
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users';")
table_exists = cursor.fetchone() is not None

if not table_exists:
    # 创建users表
    cursor.execute('''
    CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        notification_settings TEXT DEFAULT '{}'
    )
    ''')
    print("Created users table with notification_settings column")
else:
    # 检查表中是否有notification_settings列
    cursor.execute("PRAGMA table_info(users)")
    columns = [column[1] for column in cursor.fetchall()]
    if 'notification_settings' not in columns:
        # 添加notification_settings列
        cursor.execute("ALTER TABLE users ADD COLUMN notification_settings TEXT DEFAULT '{}'")
        print("Added notification_settings column to users table")
    else:
        print("Users table already has notification_settings column")

# 提交更改并关闭连接
conn.commit()
conn.close()