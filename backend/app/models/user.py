from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, func

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(128), nullable=False)
    avatar = Column(String(200))
    created_at = Column(DateTime, default=func.now())
