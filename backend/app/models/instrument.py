"""
品种特性模型
存储期货和股票品种的基础特性和交易规则
"""
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Index
from sqlalchemy.sql import func
from app.db import Base


class Instrument(Base):
    """品种特性表"""
    __tablename__ = "instruments"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # 基础信息
    symbol = Column(String(20), unique=True, nullable=False, index=True, comment="品种代码")
    name = Column(String(50), nullable=False, comment="品种名称")
    exchange = Column(String(10), nullable=False, index=True, comment="交易所")
    
    # 合约规格
    multiplier = Column(Float, default=1.0, comment="合约乘数")
    price_tick = Column(Float, default=0.01, comment="最小变动价位")
    
    # 交易规则
    margin_rate = Column(Float, default=0.1, comment="保证金比例")
    limit_up_down = Column(Float, default=0.1, comment="涨跌停幅度")
    
    # 交易时间
    day_session_start = Column(String(10), default="09:00", comment="日盘开始时间")
    day_session_end = Column(String(10), default="15:00", comment="日盘结束时间")
    has_night_session = Column(Boolean, default=False, comment="是否有夜盘")
    night_session_start = Column(String(10), nullable=True, comment="夜盘开始时间")
    night_session_end = Column(String(10), nullable=True, comment="夜盘结束时间")
    
    # 手续费
    open_fee_rate = Column(Float, default=0.0001, comment="开仓手续费率")
    close_fee_rate = Column(Float, default=0.0001, comment="平仓手续费率")
    close_today_fee_rate = Column(Float, nullable=True, comment="平今手续费率")
    min_fee = Column(Float, default=0.0, comment="最小手续费")
    
    # 交割月规则
    delivery_month = Column(String(10), nullable=True, comment="交割月份")
    is_deliverable = Column(Boolean, default=True, comment="是否可交割")
    
    # 品种分类
    category = Column(String(20), default="commodity", comment="品种类别")
    volatility_level = Column(String(10), default="medium", comment="波动性等级: low/medium/high")
    
    # 状态
    is_active = Column(Boolean, default=True, comment="是否可交易")
    
    # 时间戳
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    __table_args__ = (
        Index('idx_instrument_exchange_symbol', 'exchange', 'symbol'),
        Index('idx_instrument_category', 'category'),
        Index('idx_instrument_volatility', 'volatility_level'),
    )
    
    def to_dict(self):
        """转换为字典"""
        return {
            "id": self.id,
            "symbol": self.symbol,
            "name": self.name,
            "exchange": self.exchange,
            "multiplier": self.multiplier,
            "price_tick": self.price_tick,
            "margin_rate": self.margin_rate,
            "limit_up_down": self.limit_up_down,
            "day_session_start": self.day_session_start,
            "day_session_end": self.day_session_end,
            "has_night_session": self.has_night_session,
            "night_session_start": self.night_session_start,
            "night_session_end": self.night_session_end,
            "open_fee_rate": self.open_fee_rate,
            "close_fee_rate": self.close_fee_rate,
            "close_today_fee_rate": self.close_today_fee_rate,
            "min_fee": self.min_fee,
            "delivery_month": self.delivery_month,
            "is_deliverable": self.is_deliverable,
            "category": self.category,
            "volatility_level": self.volatility_level,
            "is_active": self.is_active,
        }
