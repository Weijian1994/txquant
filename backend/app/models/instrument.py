"""品种模型"""
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Index
from sqlalchemy.sql import func
from app.db import Base


class Instrument(Base):
    """品种表"""
    __tablename__ = "instruments"
    
    # 添加索引
    __table_args__ = (
        Index('idx_instruments_exchange', 'exchange'),
    )
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    symbol = Column(String(20), unique=True, nullable=False, index=True)  # 品种代码
    name = Column(String(50), nullable=False)  # 品种名称
    exchange = Column(String(20), nullable=False)  # 交易所
    multiplier = Column(Float, nullable=False, default=10.0)  # 合约乘数
    min_price = Column(Float, nullable=False, default=0.01)  # 最小变动价位
    margin_rate = Column(Float, nullable=False, default=0.15)  # 保证金比例
    limit_up_down = Column(Float, nullable=False, default=0.04)  # 涨跌停幅度
    fee_rate = Column(Float, nullable=False, default=0.0001)  # 手续费率
    volatility_level = Column(Integer, default=1)  # 波动性等级
    has_night_session = Column(Boolean, default=False)  # 是否有夜盘
    trading_hours = Column(String(100))  # 交易时间
    is_active = Column(Boolean, default=True)  # 是否活跃
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())
