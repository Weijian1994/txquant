from datetime import datetime
from sqlalchemy import Column, Integer, ForeignKey, String, DateTime, Enum, func, Float
import enum

from app.db import Base


class FutureMode(str, enum.Enum):
    sim = "sim"


class FutureAccount(Base):
    __tablename__ = "future_accounts"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    account_id = Column(String(50), nullable=False)
    password_encrypted = Column(String(200), nullable=False)
    mode = Column(Enum(FutureMode), default=FutureMode.sim, nullable=False)
    created_at = Column(DateTime, default=func.now())


class Account(Base):
    __tablename__ = "accounts"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    total_asset = Column(Float, default=100000.0)
    available = Column(Float, default=100000.0)
    today_pnl = Column(Float, default=0.0)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
