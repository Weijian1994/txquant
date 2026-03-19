import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.db import get_db
from app.models.strategy import Strategy, StrategyStatus

# 创建策略配置
db = next(get_db())

# 检查是否已有策略
strategy = db.query(Strategy).first()
if not strategy:
    # 创建新策略
    strategy_config = {
        "symbols": [
            {
                "code": "rb2605",
                "enabled": True,
                "market": "future",
                "liquidity": 1.0,
                "trend": 1.0,
                "volatility": 1.0,
                "volume": 1,
                "risk": {
                    "max_position_per_symbol": 10,
                    "daily_loss_limit": 5000
                }
            }
        ],
        "risk": {
            "max_position_per_symbol": 10,
            "daily_loss_limit": 5000
        }
    }
    
    new_strategy = Strategy(
        user_id=1,  # 假设用户ID为1
        config=strategy_config,
        status=StrategyStatus.running
    )
    db.add(new_strategy)
    db.commit()
    print("策略创建成功")
else:
    print("策略已存在")

db.close()
