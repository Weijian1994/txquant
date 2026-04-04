"""市场时间工具类"""
from datetime import datetime, time as Time
from typing import Tuple


class MarketTime:
    """市场时间判断工具类"""
    
    # 交易时间定义
    DAY_START1 = Time(9, 0, 0)
    DAY_END1 = Time(11, 30, 0)
    DAY_START2 = Time(13, 30, 0)
    DAY_END2 = Time(15, 0, 0)
    NIGHT_START = Time(21, 0, 0)
    NIGHT_END = Time(2, 30, 0)
    
    @staticmethod
    def is_trading_hours() -> bool:
        """判断当前是否是交易时间"""
        now = datetime.now()
        current_time = now.time()
        
        # 日盘时间判断
        if (MarketTime.DAY_START1 <= current_time <= MarketTime.DAY_END1) or \
           (MarketTime.DAY_START2 <= current_time <= MarketTime.DAY_END2):
            return True
        
        # 夜盘时间判断（跨越午夜）
        if MarketTime.NIGHT_START <= current_time or current_time <= MarketTime.NIGHT_END:
            return True
        
        return False
    
    @staticmethod
    def get_market_status() -> Tuple[str, str]:
        """获取市场状态
        
        Returns:
            Tuple[str, str]: (状态, 描述)
                状态: 'trading', 'closed', 'lunch_break', 'night_premarket'
        """
        now = datetime.now()
        current_time = now.time()
        weekday = now.weekday()
        
        # 周末
        if weekday >= 5:
            return 'closed', '周末休市'
        
        # 日盘时间
        if MarketTime.DAY_START1 <= current_time <= MarketTime.DAY_END1:
            return 'trading', '日盘交易中'
        
        if MarketTime.DAY_START2 <= current_time <= MarketTime.DAY_END2:
            return 'trading', '日盘交易中'
        
        # 午休
        if Time(11, 30, 0) <= current_time <= Time(13, 0, 0):
            return 'lunch_break', '午休'
        
        # 夜盘时间
        if MarketTime.NIGHT_START <= current_time or current_time <= MarketTime.NIGHT_END:
            return 'trading', '夜盘交易中'
        
        # 其他时间
        return 'closed', '休市'
    
    @staticmethod
    def get_sleep_time() -> int:
        """获取建议的睡眠时间（秒）"""
        status, _ = MarketTime.get_market_status()
        now = datetime.now()
        weekday = now.weekday()
        current_time = now.time()
        
        if status == 'trading':
            return 1  # 交易时间：1秒
        elif status == 'lunch_break':
            return 120  # 午休：2分钟
        elif weekday >= 5:
            return 1800  # 周末：30分钟
        elif Time(3, 0, 0) <= current_time <= Time(8, 30, 0):
            return 600  # 深夜：10分钟
        else:
            return 300  # 其他：5分钟
