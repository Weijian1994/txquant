from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, func, Text
import json

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(128), nullable=False)
    avatar = Column(String(200))
    created_at = Column(DateTime, default=func.now())
    push_subscription = Column(Text, nullable=True)
    notification_settings = Column(Text, nullable=True)
    
    @property
    def push_subscription_dict(self):
        """获取推送订阅信息字典"""
        if self.push_subscription:
            try:
                return json.loads(self.push_subscription)
            except:
                return None
        return None
    
    @push_subscription_dict.setter
    def push_subscription_dict(self, value):
        """设置推送订阅信息字典"""
        if value:
            self.push_subscription = json.dumps(value)
        else:
            self.push_subscription = None
    
    @property
    def notification_settings_dict(self):
        """获取通知设置字典"""
        if self.notification_settings:
            try:
                return json.loads(self.notification_settings)
            except:
                return {
                    "enabled": False,
                    "tradeExecution": True,
                    "profitLoss": True
                }
        return {
            "enabled": False,
            "tradeExecution": True,
            "profitLoss": True
        }
    
    @notification_settings_dict.setter
    def notification_settings_dict(self, value):
        """设置通知设置字典"""
        if value:
            self.notification_settings = json.dumps(value)
        else:
            self.notification_settings = None
