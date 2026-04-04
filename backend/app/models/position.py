from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Enum, ForeignKey, func
import enum

from app.db import Base


class PositionDirection(str, enum.Enum):
    long = "long"
    short = "short"


class PositionMarket(str, enum.Enum):
    stock = "stock"
    future = "future"


class Position(Base):
    __tablename__ = "positions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    symbol = Column(String(20), nullable=False, index=True)
    direction = Column(String(5), nullable=False)  # 使用String类型，与数据库一致
    volume = Column(Float, nullable=False)  # 实际成交仓位
    entry_price = Column(Float)  # 下单价格
    current_price = Column(Float)
    unrealized_pnl = Column(Float)
    fee = Column(Float, default=0.0)  # 手续费
    market = Column(String(6), default="future", index=True)  # 使用String类型，与数据库一致
    mode = Column(String(10), default="sim")  # sim 或 real
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
