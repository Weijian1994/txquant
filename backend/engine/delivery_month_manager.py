import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class DeliveryMonthManager:
    """交割月管理器
    
    根据不同交易所的交割月规则管理持仓：
    - 大商所、郑商所、广期所：自然人不得进入交割月
    - 上期所、能源中心：除特殊品种外，可进入交割月但需调整为整数倍
    """
    
    # 交易所映射（全部使用小写）
    EXCHANGE_MAP = {
        # 上海期货交易所
        'SHFE': ['au', 'ag', 'cu', 'al', 'zn', 'pb', 'ni', 'sn', 
                'rb', 'wr', 'hc', 'ss', 'fu', 'bu', 'ru', 'nr', 'sp'],
        # 大连商品交易所
        'DCE': ['a', 'b', 'c', 'cs', 'i', 'j', 'jd', 'jm', 'l', 
                'm', 'p', 'pp', 'v', 'y', 'eg', 'eb', 'pg', 'rr', 'lh'],
        # 郑州商品交易所
        'CZCE': ['ap', 'cf', 'cy', 'fg', 'ma', 'pf', 'pk', 'rm', 
                 'sa', 'sf', 'sm', 'sr', 'ta', 'ur', 'zc', 'wh', 'pm', 'ri'],
        # 广州期货交易所
        'GFEX': ['lc', 'si', 'co', 'li'],
        # 上海国际能源交易中心
        'INE': ['sc', 'lu', 'bc']
    }
    
    # 上期所/能源中心需要调整为整数倍的品种（大部分品种整数倍为1）
    EXCEPTION_VOLUME_MULTIPLES = {
        'fu': 10,    # 燃料油 10手
        'sc': 1,     # 原油 1手
        'lu': 1,     # 低硫燃料油 1手
        'bc': 1,     # 国际铜 1手
    }
    
    def __init__(self):
        self.is_natural_person = True
    
    def get_exchange(self, symbol: str) -> Optional[str]:
        """根据合约代码获取交易所
        
        Args:
            symbol: 合约代码，如 rb2605, AU2606
            
        Returns:
            交易所代码，如 SHFE, DCE, CZCE, GFEX, INE
        """
        if not symbol:
            return None
        
        symbol = symbol.lower()
        
        # 提取品种代码（找到第一个数字前的所有字母）
        prefix = ''
        for c in symbol:
            if c.isalpha():
                prefix += c
            else:
                break
        
        if not prefix:
            return None
        
        # 先尝试精确匹配
        for exchange, products in self.EXCHANGE_MAP.items():
            if prefix in products:
                return exchange
        
        # 再尝试前缀匹配（处理CF, MA等品种）
        for exchange, products in self.EXCHANGE_MAP.items():
            for product in products:
                if product.startswith(prefix) or prefix.startswith(product):
                    return exchange
        
        return None
    
    def parse_contract_month(self, symbol: str) -> Optional[Tuple[int, int]]:
        """解析合约月份
        
        Args:
            symbol: 合约代码，如 rb2605, AU2606
            
        Returns:
            (年, 月) 元组
        """
        if not symbol:
            return None
        
        # 提取数字部分
        digits = []
        for c in symbol:
            if c.isdigit():
                digits.append(c)
            elif digits:
                break
        
        if len(digits) < 4:
            return None
        
        # 处理年份和月份
        digits_str = ''.join(digits)
        
        # 可能的格式：2605 -> 2026年5月
        if len(digits_str) == 4:
            year = 2000 + int(digits_str[:2])
            month = int(digits_str[2:])
        elif len(digits_str) >= 6:
            # 如 202605
            year = int(digits_str[:4])
            month = int(digits_str[4:6])
        else:
            return None
        
        if month < 1 or month > 12:
            return None
        
        return (year, month)
    
    def get_delivery_month_start(self, symbol: str) -> Optional[datetime]:
        """获取交割月开始日期
        
        Args:
            symbol: 合约代码
            
        Returns:
            交割月第一天
        """
        contract_month = self.parse_contract_month(symbol)
        if not contract_month:
            return None
        
        year, month = contract_month
        return datetime(year, month, 1)
    
    def get_last_trading_day_before_delivery(self, symbol: str) -> Optional[datetime]:
        """获取交割月前最后一个交易日
        
        大商所、郑商所、广期所：交割月前一交易日收盘前必须平仓
        
        Args:
            symbol: 合约代码
            
        Returns:
            最后一个交易日
        """
        delivery_start = self.get_delivery_month_start(symbol)
        if not delivery_start:
            return None
        
        # 交割月前一个月的最后一天
        if delivery_start.month == 1:
            last_month = datetime(delivery_start.year - 1, 12, 31)
        else:
            # 简单处理：交割月前一个月的最后一个工作日
            last_month = delivery_start - timedelta(days=1)
            
            # 回退到周五如果是周末
            while last_month.weekday() >= 5:  # 5=周六, 6=周日
                last_month -= timedelta(days=1)
        
        return last_month
    
    def is_approaching_delivery_month(self, symbol: str, days_before: int = 15) -> bool:
        """检查是否临近交割月
        
        Args:
            symbol: 合约代码
            days_before: 提前多少天提醒
            
        Returns:
            是否临近交割月
        """
        last_trading_day = self.get_last_trading_day_before_delivery(symbol)
        if not last_trading_day:
            return False
        
        today = datetime.now().date()
        warning_start = last_trading_day - timedelta(days=days_before)
        
        return today >= warning_start.date() and today <= last_trading_day.date()
    
    def should_close_before_delivery(self, symbol: str) -> Tuple[bool, str]:
        """检查是否应该在交割月前平仓
        
        大商所、郑商所、广期所：自然人不得进入交割月
        
        Args:
            symbol: 合约代码
            
        Returns:
            (是否需要平仓, 原因说明)
        """
        if not self.is_natural_person:
            return False, '法人客户可进入交割月'
        
        exchange = self.get_exchange(symbol)
        if not exchange:
            return False, '无法识别交易所'
        
        if exchange in ['DCE', 'CZCE', 'GFEX']:
            # 大商所、郑商所、广期所：自然人不得进入交割月
            if self.is_approaching_delivery_month(symbol, days_before=7):
                last_day = self.get_last_trading_day_before_delivery(symbol)
                return True, f'该品种({exchange})自然人不得进入交割月，请于{last_day.strftime("%Y-%m-%d")}前平仓'
            
            return False, '未到交割月限制时间'
        
        return False, '该交易所品种可进入交割月'
    
    def should_adjust_to_integer_multiple(self, symbol: str, volume: int) -> Tuple[bool, int, str]:
        """检查是否需要调整为整数倍持仓
        
        上期所、能源中心：除特殊品种外，可进入交割月但需调整为整数倍
        
        Args:
            symbol: 合约代码
            volume: 当前持仓量
            
        Returns:
            (是否需要调整, 建议持仓量, 原因说明)
        """
        exchange = self.get_exchange(symbol)
        if not exchange:
            return False, volume, '无法识别交易所'
        
        if exchange not in ['SHFE', 'INE']:
            return False, volume, '该交易所品种无需调整'
        
        # 提取品种代码
        symbol_lower = symbol.lower()
        prefix = ''
        
        # 尝试匹配品种
        for product in self.EXCEPTION_VOLUME_MULTIPLES.keys():
            if symbol_lower.startswith(product):
                prefix = product
                break
        
        if not prefix:
            # 普通品种，整数倍为1
            return False, volume, '普通品种无需调整'
        
        # 获取整数倍
        multiple = self.EXCEPTION_VOLUME_MULTIPLES.get(prefix, 1)
        
        # 检查是否为整数倍
        if volume % multiple == 0:
            return False, volume, '当前持仓已是整数倍'
        
        # 计算建议持仓量（向下取整）
        suggested = (volume // multiple) * multiple
        return True, suggested, f'该品种需调整为{multiple}手的整数倍，建议调整为{suggested}手'
    
    def check_delivery_month(self, symbol: str, volume: int) -> Dict:
        """综合检查交割月规则
        
        Args:
            symbol: 合约代码
            volume: 当前持仓量
            
        Returns:
            检查结果字典
        """
        result = {
            'symbol': symbol,
            'exchange': self.get_exchange(symbol),
            'delivery_month': None,
            'should_close': False,
            'close_reason': '',
            'should_adjust': False,
            'suggested_volume': volume,
            'adjust_reason': '',
            'is_warning': False,
            'warning_days': 0
        }
        
        # 获取交割月信息
        contract_month = self.parse_contract_month(symbol)
        if contract_month:
            year, month = contract_month
            result['delivery_month'] = f'{year}-{month:02d}'
        
        # 检查是否需要平仓
        should_close, close_reason = self.should_close_before_delivery(symbol)
        result['should_close'] = should_close
        result['close_reason'] = close_reason
        
        # 检查是否需要调整为整数倍
        should_adjust, suggested_volume, adjust_reason = self.should_adjust_to_integer_multiple(symbol, volume)
        result['should_adjust'] = should_adjust
        result['suggested_volume'] = suggested_volume
        result['adjust_reason'] = adjust_reason
        
        # 检查是否临近交割月（提前15天提醒）
        if self.is_approaching_delivery_month(symbol, days_before=15):
            result['is_warning'] = True
            last_trading_day = self.get_last_trading_day_before_delivery(symbol)
            if last_trading_day:
                days_remaining = (last_trading_day.date() - datetime.now().date()).days
                result['warning_days'] = max(0, days_remaining)
        
        return result
