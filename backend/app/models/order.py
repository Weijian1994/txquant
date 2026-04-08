from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Enum, func
import enum

from app.db import Base


class OrderStatus(str, enum.Enum):
    pending = "pending"
    submitted = "submitted"
    partial_filled = "partial_filled"
    filled = "filled"
    canceled = "canceled"
    rejected = "rejected"


class OrderDirection(str, enum.Enum):
    buy = "buy"
    sell = "sell"


class Market(str, enum.Enum):
    stock = "stock"
    future = "future"


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    order_id = Column(String(50), index=True)
    symbol = Column(String(20), index=True)
    direction = Column(Enum(OrderDirection))
    volume = Column(Float)
    price = Column(Float)
    status = Column(Enum(OrderStatus), default=OrderStatus.pending, index=True)
    market = Column(Enum(Market), index=True)
    pnl = Column(Float, nullable=True) # 成交盈亏
    fee = Column(Float, nullable=True) # 成交手续费
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
