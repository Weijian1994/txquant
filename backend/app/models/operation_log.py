from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, JSON, Float, func

from app.db import Base


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False)
    op_type = Column(String(50), nullable=False)
    details = Column(JSON)
    ip = Column(String(50))
    user_agent = Column(String(255))
    result = Column(String(20))  # success, error
    duration = Column(Float)  # 操作耗时（秒）
    created_at = Column(DateTime, default=func.now())
