from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Enum, func
import enum

from app.db import Base


class OrderStatus(str, enum.Enum):
    pending = "pending"
    submitted = "submitted"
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
    user_id = Column(Integer, nullable=False)
    order_id = Column(String(50))
    symbol = Column(String(20))
    direction = Column(Enum(OrderDirection))
    volume = Column(Float)
    price = Column(Float)
    status = Column(Enum(OrderStatus), default=OrderStatus.pending)
    market = Column(Enum(Market))
    pnl = Column(Float, nullable=True) # 成交盈亏
    fee = Column(Float, nullable=True) # 成交手续费
    created_at = Column(DateTime, default=func.now())
