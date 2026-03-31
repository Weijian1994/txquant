# -*- coding: utf-8 -*-
"""
检查策略配置
"""
from app.db import get_db
from app.models.strategy import Strategy

if __name__ == "__main__":
    db = next(get_db())
    try:
        strategies = db.query(Strategy).all()
        for s in strategies:
            print(f"Strategy ID: {s.id}")
            print(f"User ID: {s.user_id}")
            print(f"Status: {s.status}")
            print(f"Config: {s.config}")
            print("=" * 50)
    finally:
        db.close()