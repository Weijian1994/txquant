
import os
import sys
from pathlib import Path

# Add backend to path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.append(str(backend_dir))

from app.db import SessionLocal
from app.models.strategy import Strategy
from app.models.user import User
from app.models.position import Position
from app.models.account import FutureAccount, Account

def check_db_health():
    db = SessionLocal()
    try:
        users = db.query(User).all()
        print(f"Users count: {len(users)}")
        strategies = db.query(Strategy).all()
        print(f"Strategies count: {len(strategies)}")
        positions = db.query(Position).all()
        print(f"Positions count: {len(positions)}")
        for p in positions:
            print(f"  - {p.symbol} {p.direction} vol={p.volume} pnl={p.unrealized_pnl}")
            
        future_accounts = db.query(FutureAccount).all()
        print(f"Future accounts (credentials) count: {len(future_accounts)}")
        
        accounts = db.query(Account).all()
        print(f"Accounts (assets) count: {len(accounts)}")
        for a in accounts:
            print(f"  - User {a.user_id}: total={a.total_asset} pnl={a.today_pnl}")
            
        print("Database health check: OK")
    except Exception as e:
        print(f"Database health check FAILED: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()

if __name__ == "__main__":
    check_db_health()
