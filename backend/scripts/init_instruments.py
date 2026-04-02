#!/usr/bin/env python3
"""
初始化期货品种数据
"""

import sys
import os

# 确保工作目录在backend目录
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(backend_dir)

# 添加项目根目录到Python路径
sys.path.insert(0, backend_dir)

from app.db import get_db
from app.models.instrument import Instrument


def init_instruments():
    """初始化期货品种数据"""
    db = next(get_db())
    
    # 检查是否已存在数据
    existing_count = db.query(Instrument).count()
    if existing_count > 0:
        print(f"数据库中已存在 {existing_count} 条品种数据，跳过初始化")
        return
    
    # 期货品种数据
    instruments = [
        # 螺纹钢
        {
            "symbol": "rb2605",
            "name": "螺纹钢",
            "exchange": "SHFE",
            "multiplier": 10.0,
            "price_tick": 1.0,
            "margin_rate": 0.08,
            "limit_up_down": 0.04,
            "day_session_start": "09:00",
            "day_session_end": "15:00",
            "has_night_session": True,
            "night_session_start": "21:00",
            "night_session_end": "23:00",
            "open_fee_rate": 0.0001,
            "close_fee_rate": 0.0001,
            "close_today_fee_rate": 0.0001,
            "min_fee": 1.0,
            "delivery_month": "05,10",
            "is_deliverable": True,
            "category": "黑色金属",
            "volatility_level": "medium",
            "is_active": True
        },
        # 白银
        {
            "symbol": "ag2608",
            "name": "白银",
            "exchange": "SHFE",
            "multiplier": 15.0,
            "price_tick": 1.0,
            "margin_rate": 0.12,
            "limit_up_down": 0.06,
            "day_session_start": "09:00",
            "day_session_end": "15:00",
            "has_night_session": True,
            "night_session_start": "21:00",
            "night_session_end": "02:30",
            "open_fee_rate": 0.0001,
            "close_fee_rate": 0.0001,
            "close_today_fee_rate": 0.0001,
            "min_fee": 1.0,
            "delivery_month": "06,12",
            "is_deliverable": True,
            "category": "贵金属",
            "volatility_level": "high",
            "is_active": True
        },
        # 铜
        {
            "symbol": "cu2606",
            "name": "铜",
            "exchange": "SHFE",
            "multiplier": 5.0,
            "price_tick": 10.0,
            "margin_rate": 0.10,
            "limit_up_down": 0.04,
            "day_session_start": "09:00",
            "day_session_end": "15:00",
            "has_night_session": True,
            "night_session_start": "21:00",
            "night_session_end": "01:00",
            "open_fee_rate": 0.00005,
            "close_fee_rate": 0.00005,
            "close_today_fee_rate": 0.00005,
            "min_fee": 5.0,
            "delivery_month": "01,02,03,04,05,06,07,08,09,10,11,12",
            "is_deliverable": True,
            "category": "有色金属",
            "volatility_level": "medium",
            "is_active": True
        },
        # 铝
        {
            "symbol": "al2606",
            "name": "铝",
            "exchange": "SHFE",
            "multiplier": 5.0,
            "price_tick": 5.0,
            "margin_rate": 0.08,
            "limit_up_down": 0.04,
            "day_session_start": "09:00",
            "day_session_end": "15:00",
            "has_night_session": True,
            "night_session_start": "21:00",
            "night_session_end": "01:00",
            "open_fee_rate": 0.00005,
            "close_fee_rate": 0.00005,
            "close_today_fee_rate": 0.00005,
            "min_fee": 5.0,
            "delivery_month": "01,02,03,04,05,06,07,08,09,10,11,12",
            "is_deliverable": True,
            "category": "有色金属",
            "volatility_level": "low",
            "is_active": True
        },
        # 锌
        {
            "symbol": "zn2606",
            "name": "锌",
            "exchange": "SHFE",
            "multiplier": 5.0,
            "price_tick": 5.0,
            "margin_rate": 0.08,
            "limit_up_down": 0.04,
            "day_session_start": "09:00",
            "day_session_end": "15:00",
            "has_night_session": True,
            "night_session_start": "21:00",
            "night_session_end": "01:00",
            "open_fee_rate": 0.00005,
            "close_fee_rate": 0.00005,
            "close_today_fee_rate": 0.00005,
            "min_fee": 5.0,
            "delivery_month": "01,02,03,04,05,06,07,08,09,10,11,12",
            "is_deliverable": True,
            "category": "有色金属",
            "volatility_level": "medium",
            "is_active": True
        }
    ]
    
    # 插入数据
    for instrument_data in instruments:
        instrument = Instrument(**instrument_data)
        db.add(instrument)
    
    try:
        db.commit()
        print(f"成功初始化 {len(instruments)} 条期货品种数据")
    except Exception as e:
        db.rollback()
        print(f"初始化数据失败: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    init_instruments()
