import sqlite3
import json

conn = sqlite3.connect('txquant.db')
cursor = conn.cursor()

# 更新品种参数，提高流动性、趋势性和波动性系数
new_config = {
    "symbols": [
        {
            "code": "rb2605",
            "market": "future",
            "liquidity": 1.3,
            "trend": 1.3,
            "volatility": 1.3,
            "enabled": True,
            "mode": "sim",
            "risk": {
                "max_position": 1,
                "stop_loss": None,
                "take_profit": None,
                "max_trades_per_day": None
            }
        },
        {
            "code": "ag2608",
            "market": "future",
            "liquidity": 1.3,
            "trend": 1.3,
            "volatility": 1.3,
            "enabled": True,
            "mode": "sim",
            "risk": {
                "max_position": 10,
                "stop_loss": 2.0,
                "take_profit": 5.0,
                "max_trades_per_day": None
            }
        }
    ],
    "risk": {
        "max_position_stock": 10,
        "max_position_future": 10,
        "daily_loss_limit": 5000.0
    }
}

cursor.execute('UPDATE strategies SET config = ? WHERE user_id = 1', (json.dumps(new_config),))
conn.commit()
conn.close()
print('品种参数已更新')
