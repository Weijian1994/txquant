
import os
import sys
from pathlib import Path

# Add backend to path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.append(str(backend_dir))

from app.db import SessionLocal
from app.models.strategy import Strategy, StrategyStatus

def force_save_strategy():
    db = SessionLocal()
    try:
        row = db.query(Strategy).filter(Strategy.user_id == 1).first()
        config = {
            "symbols": [
                {
                    "code": "rb2605", 
                    "market": "future", 
                    "enabled": True, 
                    "mode": "sim",
                    "liquidity": 1,
                    "trend": 1,
                    "volatility": 1,
                    "fast_period": 3,
                    "slow_period": 8,
                    "risk": {"max_position": 10, "stop_loss": 2, "take_profit": 5}
                },
                {
                    "code": "ag2606", 
                    "market": "future", 
                    "enabled": True, 
                    "mode": "sim",
                    "liquidity": 1,
                    "trend": 1,
                    "volatility": 1,
                    "fast_period": 3,
                    "slow_period": 8,
                    "risk": {"max_position": 10, "stop_loss": 2, "take_profit": 5}
                },
                {
                    "code": "au2606", 
                    "market": "future", 
                    "enabled": True, 
                    "mode": "sim",
                    "liquidity": 1,
                    "trend": 1,
                    "volatility": 1,
                    "fast_period": 5,
                    "slow_period": 12,
                    "risk": {"max_position": 10, "stop_loss": 2, "take_profit": 5}
                }
            ],
            "risk": {"max_position_stock": 10, "max_position_future": 10, "daily_loss_limit": 5000}
        }
        if not row:
            row = Strategy(user_id=1, config=config, status=StrategyStatus.running)
            db.add(row)
        else:
            row.config = config
            row.status = StrategyStatus.running
        db.commit()
        print("Strategy saved successfully for user 1")
    finally:
        db.close()

if __name__ == "__main__":
    force_save_strategy()
