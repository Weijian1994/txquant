"""品种信息工具类"""
from typing import Optional, Dict
from app.db import SessionLocal
from app.core.cache import cache
import logging

logger = logging.getLogger(__name__)


class InstrumentHelper:
    """品种信息工具类"""
    
    @staticmethod
    def get_instrument_info(symbol: str) -> Optional[Dict]:
        """获取品种信息
        
        Args:
            symbol: 品种代码
            
        Returns:
            Dict: 品种信息，包含 name, exchange, multiplier 等
        """
        # 从缓存获取
        cache_key = f"instrument:{symbol}"
        cached_info = cache.get(cache_key)
        if cached_info:
            return cached_info
        
        # 从数据库获取
        db = SessionLocal()
        try:
            from app.models.instrument import Instrument
            instrument = db.query(Instrument).filter(
                Instrument.symbol == symbol
            ).first()
            
            if instrument:
                info = {
                    'symbol': instrument.symbol,
                    'name': instrument.name,
                    'exchange': instrument.exchange,
                    'multiplier': instrument.multiplier,
                    'min_price': instrument.min_price,
                    'trading_hours': instrument.trading_hours
                }
                # 缓存1小时
                cache.set(cache_key, info, expire=3600)
                return info
            
        except Exception as e:
            logger.error(f"获取品种信息失败: {e}")
        finally:
            db.close()
        
        # 如果数据库中没有，返回默认信息
        return {
            'symbol': symbol,
            'name': symbol,
            'exchange': 'UNKNOWN',
            'multiplier': 10.0,
            'min_price': 1.0
        }
    
    @staticmethod
    def get_instrument_name(symbol: str) -> str:
        """获取品种名称"""
        info = InstrumentHelper.get_instrument_info(symbol)
        return info.get('name', symbol) if info else symbol
    
    @staticmethod
    def get_multiplier(symbol: str) -> float:
        """获取合约乘数"""
        info = InstrumentHelper.get_instrument_info(symbol)
        return info.get('multiplier', 10.0) if info else 10.0
    
    @staticmethod
    def get_exchange(symbol: str) -> str:
        """获取交易所"""
        info = InstrumentHelper.get_instrument_info(symbol)
        return info.get('exchange', 'UNKNOWN') if info else 'UNKNOWN'
