from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, JSON, func

from app.db import Base


class OperationLog(Base):
    __tablename__ = "operation_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False)
    op_type = Column(String(50), nullable=False)
    details = Column(JSON)
    ip = Column(String(50))
    created_at = Column(DateTime, default=func.now())
