from datetime import datetime
from sqlalchemy import Column, Integer, ForeignKey, String, DateTime, Enum, func, Float
import enum

from app.db import Base


class FutureMode(str, enum.Enum):
    sim = "sim"


class StockMode(str, enum.Enum):
    sim = "sim"


class FutureAccount(Base):
    __tablename__ = "future_accounts"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    account_id = Column(String(50), nullable=False)
    password_encrypted = Column(String(200), nullable=False)
    ctp_app_id = Column(String(100), nullable=True)
    ctp_auth_code = Column(String(200), nullable=True)
    mode = Column(Enum(FutureMode), default=FutureMode.sim, nullable=False)
    created_at = Column(DateTime, default=func.now())


class StockAccount(Base):
    __tablename__ = "stock_accounts"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    account_id = Column(String(50), nullable=False)
    password_encrypted = Column(String(200), nullable=False)
    broker_id = Column(String(100), nullable=True)
    mode = Column(Enum(StockMode), default=StockMode.sim, nullable=False)
    created_at = Column(DateTime, default=func.now())


class Account(Base):
    __tablename__ = "accounts"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    total_asset = Column(Float, default=100000.0) # 动态权益 (Static Balance + Floating PnL)
    static_balance = Column(Float, default=100000.0) # 静态权益 (初始资金 + 已实现盈亏)
    available = Column(Float, default=100000.0)   # 可用资金
    realized_pnl = Column(Float, default=0.0)     # 当日已实现盈亏 (已平仓)
    today_pnl = Column(Float, default=0.0)        # 当日总盈亏 (已实现 + 浮动)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
