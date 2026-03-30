"""
品种特性数据库初始化脚本
用于初始化期货品种的基础数据
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sqlalchemy.orm import Session
from app.db import SessionLocal, engine
from app.models.instrument import Instrument
from engine.instrument_manager import InstrumentManager
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def init_instruments():
    """初始化品种特性数据库"""
    logger.info("开始初始化品种特性数据库...")
    
    # 创建表
    Instrument.__table__.create(bind=engine, checkfirst=True)
    logger.info("品种特性表创建完成")
    
    # 初始化数据
    db = SessionLocal()
    try:
        manager = InstrumentManager(db)
        manager.initialize_default_instruments()
        logger.info("品种特性数据初始化完成")
        
        # 显示统计信息
        total = db.query(Instrument).count()
        logger.info(f"总共导入 {total} 个品种")
        
        # 按交易所统计
        exchanges = db.query(Instrument.exchange).distinct().all()
        for exchange in exchanges:
            count = db.query(Instrument).filter(Instrument.exchange == exchange[0]).count()
            logger.info(f"  {exchange[0]}: {count} 个品种")
        
        # 按波动性等级统计
        volatility_levels = db.query(Instrument.volatility_level).distinct().all()
        for level in volatility_levels:
            count = db.query(Instrument).filter(Instrument.volatility_level == level[0]).count()
            logger.info(f"  波动性 {level[0]}: {count} 个品种")
        
    except Exception as e:
        logger.error(f"初始化失败: {e}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    init_instruments()
