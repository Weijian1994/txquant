
import os
import sys
from pathlib import Path

# Add backend to path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.append(str(backend_dir))

from app.db import SessionLocal
from app.models.strategy import Strategy

def check_strategies():
    db = SessionLocal()
    try:
        strategies = db.query(Strategy).all()
        print(f"Total strategies: {len(strategies)}")
        for s in strategies:
            print(f"User ID: {s.user_id} | Status: {s.status}")
            print(f"Config Type: {type(s.config)}")
            print(f"Config Keys: {s.config.keys() if isinstance(s.config, dict) else 'N/A'}")
            symbols = s.config.get("symbols", []) if isinstance(s.config, dict) else []
            print(f"Symbols type: {type(symbols)}")
            print(f"Symbols count: {len(symbols)}")
            for sym in symbols:
                print(f"  - {sym.get('code')} ({sym.get('market')}) enabled={sym.get('enabled')}")
                print(f"    Params: liq={sym.get('liquidity')}, trend={sym.get('trend')}, vol={sym.get('volatility')}")
    finally:
        db.close()

if __name__ == "__main__":
    check_strategies()
