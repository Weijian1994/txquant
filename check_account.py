import sys
sys.path.insert(0, '/home/ubuntu/txquant/backend')
from app.core.db import SessionLocal
from app.models.account import Account
from app.models.position import Position

db = SessionLocal()

try:
    accounts = db.query(Account).all()
    print(f"共找到 {len(accounts)} 个账户")
    for a in accounts:
        print(f"\n账户ID: {a.id}, 用户ID: {a.user_id}")
        print(f"  static_balance: {a.static_balance}")
        print(f"  today_pnl: {a.today_pnl}")
        print(f"  realized_pnl: {a.realized_pnl}")
    
    positions = db.query(Position).all()
    print(f"\n共找到 {len(positions)} 个持仓")
    for p in positions:
        print(f"\n持仓ID: {p.id}")
        print(f"  品种: {p.symbol}")
        print(f"  方向: {p.direction}")
        print(f"  数量: {p.volume}")
        print(f"  开仓价: {p.entry_price}")
        print(f"  开仓时间: {p.created_at}")
finally:
    db.close()
