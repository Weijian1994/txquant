from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Date, Float, DateTime, Enum, JSON, func
import enum

from app.db import Base


class BacktestStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class BacktestTask(Base):
    __tablename__ = "backtest_tasks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False)
    symbols = Column(JSON, nullable=False)  # list of str
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    initial_capital = Column(Float, nullable=False)
    status = Column(Enum(BacktestStatus), default=BacktestStatus.pending, nullable=False)
    result_file = Column(String(200))
    stats = Column(JSON)
    created_at = Column(DateTime, default=func.now())
    completed_at = Column(DateTime)
