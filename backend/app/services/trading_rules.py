"""
交易规则服务：集中管理手续费、保证金率和乘数等业务规则。
"""
from typing import Dict, Any, Optional

class TradingRules:
    """集中管理各种品种的交易规则"""
    
    # 默认规则
    DEFAULT_FUTURE_FEE = 5.0  # 默认 5 元/手
    DEFAULT_STOCK_FEE_RATE = 0.0003  # 默认万分之 3
    DEFAULT_STOCK_MIN_FEE = 5.0  # 默认最低 5 元
    DEFAULT_MARGIN_RATE = 0.15  # 默认保证金率 15%
    DEFAULT_MULTIPLIER = 10  # 默认乘数 10

    # 品种特定的规则配置 (基于 2026 年最新交易所标准)
    # 注意：模拟盘中，期货公司通常会在交易所标准基础上加收一部分
    RULES = {
        # 沪金 (au)：1000克/手，交易所标准约 10-30元/手 (2025/2026 调整后)
        'au': {'fee_type': 'fixed', 'fee': 30.0, 'multiplier': 1000, 'margin_rate': 0.10}, 
        # 沪银 (ag)：15千克/手，成交金额的万分之 0.1 - 0.5
        'ag': {'fee_type': 'percent', 'fee_rate': 0.00005, 'multiplier': 15, 'margin_rate': 0.12},
        # 螺纹钢 (rb)：10吨/手，成交金额的万分之一左右
        'rb': {'fee_type': 'percent', 'fee_rate': 0.0001, 'multiplier': 10, 'margin_rate': 0.13},
        # 铜 (cu)：5吨/手
        'cu': {'fee_type': 'percent', 'fee_rate': 0.00005, 'multiplier': 5, 'margin_rate': 0.10},
        # 沪深300 (IF)：300元/点
        'IF': {'fee_type': 'percent', 'fee_rate': 0.000023, 'multiplier': 300, 'margin_rate': 0.12},
    }

    @classmethod
    def get_rules(cls, symbol: str) -> Dict[str, Any]:
        """获取品种对应的交易规则"""
        # 处理可能的交易所前缀 (如 SHFE.ag2606 -> ag2606)
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        
        # 提取品种前缀 (如 ag2606 -> ag)
        import re
        match = re.match(r'^([a-zA-Z]+)', clean_symbol)
        prefix = match.group(1).lower() if match else clean_symbol.lower()
        
        # 优先匹配大写 (如 IF)
        if prefix.upper() in cls.RULES:
            return cls.RULES[prefix.upper()]
            
        return cls.RULES.get(prefix, {
            'fee_type': 'fixed', 
            'fee': cls.DEFAULT_FUTURE_FEE, 
            'multiplier': cls.DEFAULT_MULTIPLIER, 
            'margin_rate': cls.DEFAULT_MARGIN_RATE
        })

    @classmethod
    def calculate_fee(cls, symbol: str, volume: float, price: float, is_open: bool = True) -> float:
        """计算手续费 (基于名义价值)
        
        名义价值 (Notional Value) = 合约价格 * 合约乘数 * 手数
        """
        # 检查是否为股票
        is_stock = False
        if len(symbol) == 6 and symbol.isdigit():
            is_stock = True
        elif '.' in symbol:
            parts = symbol.split('.')
            # 处理 SH.600519 或 600519.SH
            if any(len(p) == 6 and p.isdigit() for p in parts):
                is_stock = True
        
        if is_stock:
            # 股票: 1手 = 100股
            notional = price * volume * 100
            return max(notional * cls.DEFAULT_STOCK_FEE_RATE, cls.DEFAULT_STOCK_MIN_FEE)
            
        # 期货手续费计算
        rules = cls.get_rules(symbol)
        multiplier = rules.get('multiplier', cls.DEFAULT_MULTIPLIER)
        
        # 名义价值 (Notional Value)
        notional = price * volume * multiplier
        
        if rules.get('fee_type') == 'fixed':
            # 虽然是固定金额/手，但逻辑上也是基于成交量的
            # 某些品种如黄金(au)是按手收固定费用
            return rules['fee'] * volume
        else:
            # 基于名义价值的百分比收费 (如 ag, rb)
            fee_rate = rules.get('fee_rate', 0.0001)
            return notional * fee_rate

    @classmethod
    def calculate_margin(cls, symbol: str, volume: float, price: float) -> float:
        """计算保证金"""
        rules = cls.get_rules(symbol)
        return price * volume * rules['multiplier'] * rules['margin_rate']

    @classmethod
    def get_multiplier(cls, symbol: str) -> int:
        """获取合约乘数"""
        return cls.get_rules(symbol)['multiplier']

    @classmethod
    def is_trading_time(cls, symbol: str) -> bool:
        """判断是否处于交易时间
        
        标准中国期货交易时间:
        - 日盘: 09:00 - 10:15, 10:30 - 11:30, 13:30 - 15:00
        - 夜盘: 21:00 - 23:00 (部分品种到 01:00 或 02:30)
        """
        from datetime import datetime, time
        now = datetime.now()
        current_time = now.time()
        
        # 周六周日不交易
        if now.weekday() >= 5:
            return False
            
        # 日盘
        if time(9, 0) <= current_time <= time(10, 15): return True
        if time(10, 30) <= current_time <= time(11, 30): return True
        if time(13, 30) <= current_time <= time(15, 0): return True
        
        # 夜盘 (简化处理，大多数品种 21:00 - 23:00)
        if time(21, 0) <= current_time <= time(23, 59): return True
        if time(0, 0) <= current_time <= time(2, 30): return True # 黄金白银等品种
        
        return False
