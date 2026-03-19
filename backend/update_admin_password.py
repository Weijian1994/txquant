import sys
from app.db import SessionLocal
from app.models.user import User
from app.core.security import get_password_hash

# 创建数据库会话
db = SessionLocal()

try:
    # 查找admin用户
    admin_user = db.query(User).filter(User.username == 'admin').first()
    
    if admin_user:
        print(f'Admin user found with ID: {admin_user.id}')
        # 更新密码为Aimbobox00!?
        admin_user.password_hash = get_password_hash('Aimbobox00!?')
        db.commit()
        print('Admin password updated successfully to: Aimbobox00!?')
    else:
        print('Admin user not found, creating new admin user...')
        # 创建新的admin用户
        new_admin = User(
            username='admin',
            password_hash=get_password_hash('Aimbobox00!?')
        )
        db.add(new_admin)
        db.commit()
        print('New admin user created with password: Aimbobox00!?')
        
finally:
    # 关闭数据库会话
    db.close()
    print('Database session closed')
