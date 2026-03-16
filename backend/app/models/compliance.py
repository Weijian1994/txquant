from datetime import datetime
from sqlalchemy import Column, Integer, ForeignKey, String, Boolean, DateTime, Enum, JSON, func
import enum

from app.db import Base


class ComplianceStatus(str, enum.Enum):
    pending = "pending"
    submitted = "submitted"
    confirmed = "confirmed"


class ComplianceFuture(Base):
    __tablename__ = "compliance_future"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    status = Column(Enum(ComplianceStatus), default=ComplianceStatus.pending, nullable=False)
    report_data = Column(JSON)
    agreement_signed = Column(Boolean, default=False)
    agreement_signed_at = Column(DateTime)
    agreement_ip = Column(String(50))
    test_record_file = Column(String(200))
    confirmation_file = Column(String(200))
    confirmed_at = Column(DateTime)


class ComplianceStock(Base):
    __tablename__ = "compliance_stock"

    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    status = Column(Enum(ComplianceStatus), default=ComplianceStatus.pending, nullable=False)
    report_data = Column(JSON)
    agreement_signed = Column(Boolean, default=False)
    agreement_signed_at = Column(DateTime)
    agreement_ip = Column(String(50))
    test_record_file = Column(String(200))
    confirmation_file = Column(String(200))
    confirmed_at = Column(DateTime)
