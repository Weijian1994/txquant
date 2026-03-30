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
    direction = Column(Enum(PositionDirection), nullable=False)
    volume = Column(Float, nullable=False)
    entry_price = Column(Float)
    current_price = Column(Float)
    unrealized_pnl = Column(Float)
    fee = Column(Float, default=0.0)  # 手续费
    market = Column(Enum(PositionMarket), default=PositionMarket.future, index=True)
    mode = Column(String(10), default="sim")  # sim 或 real
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
