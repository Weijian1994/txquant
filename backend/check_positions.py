from app.db import SessionLocal
from app.models.position import Position

db = SessionLocal()
try:
    positions = db.query(Position).all()
    print('持仓数量:', len(positions))
    for p in positions:
        print('品种:', p.symbol, '开仓价:', p.entry_price, '现价:', p.current_price, '盈亏:', p.unrealized_pnl)
finally:
    db.close()