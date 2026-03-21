from app.db import SessionLocal
from app.models.position import Position
from app.models.user import User

# 检查数据库状态
db = SessionLocal()
try:
    # 检查用户
    users = db.query(User).all()
    print('用户数量:', len(users))
    for user in users:
        print('用户ID:', user.id, '用户名:', user.username)
    
    # 检查持仓
    positions = db.query(Position).all()
    print('持仓数量:', len(positions))
    for p in positions:
        print('品种:', p.symbol, '开仓价:', p.entry_price, '现价:', p.current_price, '盈亏:', p.unrealized_pnl)
finally:
    db.close()
    print('数据库连接关闭')
