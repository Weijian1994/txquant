from datetime import datetime
from sqlalchemy import Column, Integer, ForeignKey, String, DateTime, Enum, func, Float
import enum

from app.db import Base


class FutureMode(str, enum.Enum):
    sim = "sim"
    real = "real"


class StockMode(str, enum.Enum):
    sim = "sim"
    real = "real"


class FutureAccount(Base):
    __tablename__ = "future_accounts"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    account_id = Column(String(50), nullable=False)
    password_encrypted = Column(String(200), nullable=False)
    future_company = Column(String(100), nullable=True)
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
    # 重要：TQSDK的balance/static_balance是静态余额（不包含浮动盈亏）
    # total_asset = static_balance + floating_pnl，这与 get_account_summary 函数的计算逻辑一致
    total_asset = Column(Float, default=100000.0)  # 动态权益 = static_balance + floating_pnl
    static_balance = Column(Float, default=100000.0) # 静态权益 = TQSDK的balance (不包含浮动盈亏)
    available = Column(Float, default=100000.0)   # 可用资金
    realized_pnl = Column(Float, default=0.0)     # 当日已实现盈亏 (已平仓)
    today_pnl = Column(Float, default=0.0)        # 当日总盈亏 (已实现 + 浮动)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class BalanceLog(Base):
    """资金流水记录表"""
    __tablename__ = "balance_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    log_type = Column(String(20))  # trade_pnl, fee, deposit, withdraw
    amount = Column(Float)         # 变动金额
    balance_after = Column(Float)  # 变动后余额 (Static Balance)
    symbol = Column(String(20), nullable=True)
    order_id = Column(String(50), nullable=True)
    remark = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=func.now())
