from datetime import datetime
from sqlalchemy import Column, Integer, ForeignKey, JSON, DateTime, Enum, func
import enum

from app.db import Base


class StrategyStatus(str, enum.Enum):
    running = "running"
    paused = "paused"


class Strategy(Base):
    __tablename__ = "strategies"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    config = Column(JSON, nullable=False, default=dict)  # { symbols: [...], risk: { max_position_per_symbol, daily_loss_limit } }
    status = Column(Enum(StrategyStatus), default=StrategyStatus.running, nullable=False)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
