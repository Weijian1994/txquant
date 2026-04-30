"""
交易规则服务：集中管理手续费、保证金率和乘数等业务规则。
"""
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class TradingRules:
    """集中管理各种品种的交易规则"""
    
    # 默认规则 (基于 2026 年最新标准)
    DEFAULT_FUTURE_FEE = 5.0  # 默认 5 元/手
    DEFAULT_MARGIN_RATE = 0.15  # 默认保证金率 15%
    DEFAULT_MULTIPLIER = 10  # 默认乘数 10

    # 夜盘交易时间配置（基于2026年各交易所标准）
    # 格式: (夜盘开始时间, 夜盘结束时间) - 时间以小时为单位
    # 结束时间 > 开始时间 表示跨午夜
    NIGHT_TRADING_HOURS = {
        # 上期所品种 - 黄金、白银夜盘到02:30
        'au': (21, 2.5),  # 21:00 - 次日02:30
        'ag': (21, 2.5),  # 21:00 - 次日02:30
        
        # 上期所品种 - 铜、铝、锌、镍、锡夜盘到01:00
        'cu': (21, 1),    # 21:00 - 次日01:00
        'al': (21, 1),    # 21:00 - 次日01:00
        'zn': (21, 1),    # 21:00 - 次日01:00
        'ni': (21, 1),    # 21:00 - 次日01:00
        'sn': (21, 1),    # 21:00 - 次日01:00
        'pb': (21, 1),    # 21:00 - 次日01:00
        
        # 上期所品种 - 螺纹钢、热轧卷板夜盘到23:00
        'rb': (21, 23),   # 21:00 - 23:00
        'hc': (21, 23),   # 21:00 - 23:00
        
        # 能源中心品种 - 20号胶、低硫燃料油、国际铜夜盘到23:00
        'sc': (20.92, 23),  # 20:55 - 23:00 (20.92 = 20+55/60)
        'lu': (20.92, 23),  # 20:55 - 23:00
        'bc': (20.92, 23),  # 20:55 - 23:00
        
        # 大商所品种 - 大部分品种夜盘到23:00
        'i': (21, 23),    # 铁矿石 21:00 - 23:00
        'm': (21, 23),    # 豆粕 21:00 - 23:00
        'y': (21, 23),    # 豆油 21:00 - 23:00
        'p': (21, 23),    # 棕榈油 21:00 - 23:00
        'c': (21, 23),    # 玉米 21:00 - 23:00
        'a': (21, 23),    # 大豆 21:00 - 23:00
        'b': (21, 23),    # 豆二 21:00 - 23:00
        'l': (21, 23),    # 塑料 21:00 - 23:00
        'v': (21, 23),    # PVC 21:00 - 23:00
        'pp': (21, 23),   # PP 21:00 - 23:00
        'eg': (21, 23),   # 乙二醇 21:00 - 23:00
        'jm': (21, 23),   # 焦煤 21:00 - 23:00
        'j': (21, 23),    # 焦炭 21:00 - 23:00
        
        # 郑商所品种 - 大部分品种夜盘到23:00
        'TA': (21, 23),   # PTA 21:00 - 23:00
        'MA': (21, 23),   # 甲醇 21:00 - 23:00
        'RM': (21, 23),   # 菜粕 21:00 - 23:00
        'CF': (21, 23),   # 棉花 21:00 - 23:00
        'SR': (21, 23),   # 白糖 21:00 - 23:00
        'OI': (21, 23),   # 菜油 21:00 - 23:00
        'FG': (21, 23),   # 玻璃 21:00 - 23:00
        'SA': (21, 23),   # 纯碱 21:00 - 23:00
        'RM': (21, 23),   # 菜粕 21:00 - 23:00
        
        # 中金所品种 - 股指期货无夜盘
        'IF': None,       # 无夜盘
        'IC': None,       # 无夜盘
        'IH': None,       # 无夜盘
        'IM': None,       # 无夜盘
        'T': None,        # 无夜盘
        'TF': None,       # 无夜盘
        'TS': None,       # 无夜盘
    }
    
    # 通用夜盘时间（日盘统一的品种）
    DEFAULT_NIGHT_HOURS = (21, 2.5)  # 默认21:00-2:30

    # 股票交易费率 (以国金证券 2026 示例)
    STOCK_CONFIG = {
        'commission_rate': 0.0001,  # 券商全佣 (万1，含规费)
        'min_commission': 5.0,      # 佣金最低 5 元 (免五除外)
        'stamp_duty_rate': 0.0005,  # 印花税 (卖出单边万5，2026最新)
        'transfer_fee_rate': 0.00001 # 过户费 (买卖双边万0.1)
    }

    # 品种特定的规则配置 (基于 2026 年最新交易所标准 + 中银期货示例)
    # fee_type: 'fixed' (元/手) 或 'percent' (成交金额比例)
    # tick_size: 最小变动价位 (用于计算滑点)
    # slippage_ticks: 默认成交滑点 (跳数)
    # 手续费 = 交易所标准 + 期货公司加收(成交额 × 万分之0.1)
    RULES = {
        # 沪金 (au)：1000克/手，最小变动 0.02，交易所10元/手（日内平仓免手续费）
        'au': {'fee_type': 'fixed', 'fee': 10.0, 'fee_rate': 0.000001, 'close_today_fee': 0.0, 'close_today_fee_rate': 0.0, 'multiplier': 1000, 'margin_rate': 0.10, 'tick_size': 0.02, 'slippage_ticks': 1},
        # 沪银 (ag)：15千克/手，最小变动 1，交易所万分之0.5
        'ag': {'fee_type': 'percent', 'fee_rate': 0.00005, 'close_today_fee_rate': 0.00005, 'multiplier': 15, 'margin_rate': 0.12, 'tick_size': 1, 'slippage_ticks': 1},
        # 螺纹钢 (rb)：10吨/手，最小变动 1，交易所万分之1
        'rb': {'fee_type': 'percent', 'fee_rate': 0.0001, 'close_today_fee_rate': 0.0001, 'multiplier': 10, 'margin_rate': 0.13, 'tick_size': 1, 'slippage_ticks': 1},
        # 铜 (cu)：5吨/手，最小变动 10，交易所万分之0.5
        'cu': {'fee_type': 'percent', 'fee_rate': 0.00005, 'close_today_fee_rate': 0.00005, 'multiplier': 5, 'margin_rate': 0.10, 'tick_size': 10, 'slippage_ticks': 1},
        # 沪深300 (IF)：300元/点，最小变动 0.2，交易所开仓万分之0.23，平今万分之2.3
        'IF': {'fee_type': 'percent', 'fee_rate': 0.000023, 'close_today_fee_rate': 0.00023, 'multiplier': 300, 'margin_rate': 0.12, 'tick_size': 0.2, 'slippage_ticks': 1},
        # 锡 (sn)：1吨/手，最小变动 10，交易所3元/手（平今60元/手）
        'sn': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 60.0, 'close_today_fee_rate': 0.000001, 'multiplier': 1, 'margin_rate': 0.14, 'tick_size': 10, 'slippage_ticks': 1},
        # 玻璃 (FG)：20吨/手，最小变动 1，交易所6元/手
        'fg': {'fee_type': 'fixed', 'fee': 6.0, 'fee_rate': 0.000001, 'close_today_fee': 6.0, 'close_today_fee_rate': 0.000001, 'multiplier': 20, 'margin_rate': 0.12, 'tick_size': 1, 'slippage_ticks': 1},
        'ur': {'fee_type': 'fixed', 'fee': 5.0, 'fee_rate': 0.000001, 'close_today_fee': 5.0, 'close_today_fee_rate': 0.000001, 'multiplier': 20, 'margin_rate': 0.12, 'tick_size': 1, 'slippage_ticks': 1},
        # PTA：5吨/手，交易所固定3元/手
        'TA': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 3.0, 'close_today_fee_rate': 0.000001, 'multiplier': 5, 'margin_rate': 0.10, 'tick_size': 2, 'slippage_ticks': 1},
        # 甲醇 (MA)：10吨/手，交易所万分之1
        'MA': {'fee_type': 'percent', 'fee_rate': 0.0001, 'close_today_fee_rate': 0.0001, 'multiplier': 10, 'margin_rate': 0.10, 'tick_size': 1, 'slippage_ticks': 1},
        # 纯碱 (SA)：20吨/手，交易所万分之2
        'SA': {'fee_type': 'percent', 'fee_rate': 0.0002, 'close_today_fee_rate': 0.0002, 'multiplier': 20, 'margin_rate': 0.10, 'tick_size': 1, 'slippage_ticks': 1},
        # 橡胶 (ru)：10吨/手，交易所3元/手
        'ru': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 3.0, 'close_today_fee_rate': 0.000001, 'multiplier': 10, 'margin_rate': 0.12, 'tick_size': 5, 'slippage_ticks': 1},
        # 沥青 (bu)：10吨/手，交易所万分之1
        'bu': {'fee_type': 'percent', 'fee_rate': 0.0001, 'close_today_fee_rate': 0.0001, 'multiplier': 10, 'margin_rate': 0.12, 'tick_size': 2, 'slippage_ticks': 1},
        # 镍 (ni)：1吨/手，交易所3元/手
        'ni': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 3.0, 'close_today_fee_rate': 0.000001, 'multiplier': 1, 'margin_rate': 0.12, 'tick_size': 10, 'slippage_ticks': 1},
        # 锌 (zn)：5吨/手，交易所3元/手
        'zn': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 3.0, 'close_today_fee_rate': 0.000001, 'multiplier': 5, 'margin_rate': 0.12, 'tick_size': 5, 'slippage_ticks': 1},
        # 铝 (al)：5吨/手，交易所3元/手
        'al': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 3.0, 'close_today_fee_rate': 0.000001, 'multiplier': 5, 'margin_rate': 0.12, 'tick_size': 5, 'slippage_ticks': 1},
        # 玉米 (m)：10吨/手，交易所1.2元/手
        'm': {'fee_type': 'fixed', 'fee': 1.2, 'fee_rate': 0.000001, 'close_today_fee': 1.2, 'close_today_fee_rate': 0.000001, 'multiplier': 10, 'margin_rate': 0.10, 'tick_size': 1, 'slippage_ticks': 1},
        # 豆粕 (RM)：10吨/手，交易所1.5元/手
        'RM': {'fee_type': 'fixed', 'fee': 1.5, 'fee_rate': 0.000001, 'close_today_fee': 1.5, 'close_today_fee_rate': 0.000001, 'multiplier': 10, 'margin_rate': 0.10, 'tick_size': 1, 'slippage_ticks': 1},
        # 棉花 (CF)：5吨/手，交易所4.3元/手（开仓，平仓免费）
        'CF': {'fee_type': 'fixed', 'fee': 4.3, 'fee_rate': 0.000001, 'close_today_fee': 0.0, 'close_today_fee_rate': 0.000001, 'multiplier': 5, 'margin_rate': 0.12, 'tick_size': 5, 'slippage_ticks': 1},
        # 白糖 (SR)：10吨/手，交易所3元/手
        'SR': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 3.0, 'close_today_fee_rate': 0.000001, 'multiplier': 10, 'margin_rate': 0.12, 'tick_size': 1, 'slippage_ticks': 1},
        # 棕榈油 (p)：10吨/手，交易所2.5元/手
        'p': {'fee_type': 'fixed', 'fee': 2.5, 'fee_rate': 0.000001, 'close_today_fee': 2.5, 'close_today_fee_rate': 0.000001, 'multiplier': 10, 'margin_rate': 0.12, 'tick_size': 2, 'slippage_ticks': 1},
        # 聚丙烯 (pp)：5吨/手，交易所1元/手
        'pp': {'fee_type': 'fixed', 'fee': 1.0, 'fee_rate': 0.000001, 'close_today_fee': 1.0, 'close_today_fee_rate': 0.000001, 'multiplier': 5, 'margin_rate': 0.10, 'tick_size': 1, 'slippage_ticks': 1},
        # 苯乙烯 (eb)：5吨/手，交易所3元/手
        'eb': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 3.0, 'close_today_fee_rate': 0.000001, 'multiplier': 5, 'margin_rate': 0.12, 'tick_size': 1, 'slippage_ticks': 1},
        # PVC (v)：5吨/手，交易所1元/手
        'v': {'fee_type': 'fixed', 'fee': 1.0, 'fee_rate': 0.000001, 'close_today_fee': 1.0, 'close_today_fee_rate': 0.000001, 'multiplier': 5, 'margin_rate': 0.10, 'tick_size': 1, 'slippage_ticks': 1},
        # 菜油 (oi)：10吨/手，交易所2元/手
        'oi': {'fee_type': 'fixed', 'fee': 2.0, 'fee_rate': 0.000001, 'close_today_fee': 2.0, 'close_today_fee_rate': 0.000001, 'multiplier': 10, 'margin_rate': 0.12, 'tick_size': 2, 'slippage_ticks': 1},
        # 红枣 (cj)：5吨/手，交易所3元/手
        'cj': {'fee_type': 'fixed', 'fee': 3.0, 'fee_rate': 0.000001, 'close_today_fee': 3.0, 'close_today_fee_rate': 0.000001, 'multiplier': 5, 'margin_rate': 0.15, 'tick_size': 5, 'slippage_ticks': 1},
        # 铁矿石 (i)：100吨/手，交易所万分之1
        'i': {'fee_type': 'percent', 'fee_rate': 0.0001, 'close_today_fee_rate': 0.0001, 'multiplier': 100, 'margin_rate': 0.15, 'tick_size': 0.5, 'slippage_ticks': 1},
        # 鸡蛋 (jd)：5吨/手，交易所万分之1.5
        'jd': {'fee_type': 'percent', 'fee_rate': 0.00015, 'close_today_fee_rate': 0.00015, 'multiplier': 5, 'margin_rate': 0.15, 'tick_size': 1, 'slippage_ticks': 1},
        # 燃油 (fu)：10吨/手，交易所万分之0.5
        'fu': {'fee_type': 'percent', 'fee_rate': 0.00005, 'close_today_fee_rate': 0.00005, 'multiplier': 10, 'margin_rate': 0.12, 'tick_size': 1, 'slippage_ticks': 1},
    }

    @classmethod
    def get_exchange_prefix(cls, symbol: str) -> str:
        """根据合约代码返回对应的交易所前缀"""
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        import re
        match = re.match(r'^([a-zA-Z]+)', clean_symbol or "")
        code_prefix = match.group(1).lower() if match else (clean_symbol or "").lower()
        
        if code_prefix in ['au', 'ag', 'cu', 'al', 'zn', 'pb', 'ni', 'sn', 'rb', 'wr', 'hc', 'ss', 'bu', 'ru', 'sp', 'fu']:
            return 'SHFE'  # 上海期货交易所
        elif code_prefix in ['if', 'ic', 'ih', 'im', 'tf', 'ts', 't']:
            return 'CFFEX'  # 中国金融期货交易所
        elif code_prefix in ['sc', 'lu', 'bc', 'nr']:
            return 'INE'  # 上海国际能源交易中心
        elif code_prefix in ['a', 'b', 'c', 'cs', 'i', 'j', 'jd', 'jm', 'l', 'lh', 'm', 'p', 'pp', 'v', 'y', 'eg', 'eb', 'pg', 'rr', 'fb', 'bb']:
            return 'DCE'  # 大连商品交易所
        elif code_prefix in ['ap', 'cf', 'cy', 'fg', 'jr', 'lr', 'ma', 'oi', 'pm', 'pk', 'ri', 'rm', 'rs', 'sa', 'sf', 'sm', 'sr', 'ta', 'ur', 'wh', 'zc']:
            return 'CZCE'  # 郑州商品交易所
        elif code_prefix in ['lc', 'si']:
            return 'GFEX'  # 广州期货交易所
        else:
            return 'SHFE'  # 默认返回上海期货交易所

    @classmethod
    def format_tqsdk_symbol(cls, symbol: str) -> str:
        if not symbol:
            return symbol

        def _normalize_code(code: str, upper_alpha: bool) -> str:
            import re
            m = re.match(r'^([a-zA-Z]+)(\d+.*)?$', code or "")
            if not m:
                return code
            a, b = m.group(1), (m.group(2) or "")
            a = a.upper() if upper_alpha else a.lower()
            return f"{a}{b}"

        if "." in symbol:
            ex, code = symbol.split(".", 1)
            ex = (ex or "").upper()
            code = code.strip()
        else:
            ex = cls.get_exchange_prefix(symbol)
            code = symbol.strip()

        upper_alpha = ex in {"CZCE", "CFFEX", "GFEX"}
        code = _normalize_code(code, upper_alpha=upper_alpha)

        import re
        m = re.match(r'^([a-zA-Z]+)(\d+)(.*)$', code or "")
        if m and ex == "CZCE":
            a, digits, rest = m.group(1), m.group(2), m.group(3)
            if len(digits) == 4:
                digits = digits[-3:]
            code = f"{a}{digits}{rest}"

        return f"{ex}.{code}"

    @classmethod
    def get_slippage(cls, symbol: str, price: float) -> float:
        """获取品种对应的成交滑点金额"""
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        
        # 股票/基金滑点计算 (默认 万分之 1)
        if len(clean_symbol) == 6 and clean_symbol.isdigit():
            return round(price * 0.0001, 3)
            
        rules = cls.get_rules(clean_symbol)
        tick_size = rules.get('tick_size', 1.0)
        slippage_ticks = rules.get('slippage_ticks', 1)
        return tick_size * slippage_ticks

    @classmethod
    def get_rules(cls, symbol: str) -> Dict[str, Any]:
        """获取品种对应的交易规则
        
        优先从数据库读取，如果数据库中没有则使用内置规则
        """
        # 处理可能的交易所前缀 (如 SHFE.ag2606 -> ag2606)
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        
        # 提取品种前缀 (如 ag2606 -> ag)
        import re
        match = re.match(r'^([a-zA-Z]+)', clean_symbol)
        prefix = match.group(1).lower() if match else clean_symbol.lower()
        
        # 尝试从数据库读取
        try:
            from app.db import SessionLocal
            from app.models.instrument import Instrument
            
            db = SessionLocal()
            try:
                instrument = db.query(Instrument).filter(
                    Instrument.symbol == prefix,
                    Instrument.is_active == True
                ).first()
                
                if instrument:
                    logger.debug(f"从数据库读取品种规则: {prefix}")
                    return {
                        'fee_type': 'fixed',  # 数据库中暂无手续费类型，使用默认值
                        'fee': cls.DEFAULT_FUTURE_FEE,
                        'close_today_fee': None,
                        'multiplier': instrument.multiplier,
                        'margin_rate': instrument.margin_rate,
                        'tick_size': instrument.min_price,
                        'slippage_ticks': 1,
                        'limit_up_down': instrument.limit_up_down,
                        'volatility_level': instrument.volatility_level,
                        'has_night_session': instrument.has_night_session,
                    }
            finally:
                db.close()
        except Exception as e:
            logger.debug(f"从数据库读取品种规则失败: {e}")
        
        # 处理沪银不同合约的手续费率
        if prefix == 'ag':
            # 提取合约月份 (如 ag2608 -> 2608)
            month_match = re.search(r'\d{4}', clean_symbol)
            if month_match:
                month_str = month_match.group(0)
                # 根据合约月份返回不同的手续费率
                if month_str in ['2605', '2607', '2608', '2609', '2610', '2611', '2701']:
                    # 这些合约的手续费率为万分之0.5（交易所标准）
                    # 期货公司加收部分在calculate_fee中单独计算
                    return {
                        'fee_type': 'percent', 
                        'fee_rate': 0.00005,  # 交易所标准手续费率：万分之0.5
                        'close_today_fee_rate': 0.00005, 
                        'multiplier': 15, 
                        'margin_rate': 0.12, 
                        'tick_size': 1, 
                        'slippage_ticks': 1
                    }
        
        # 优先匹配大写 (如 IF)
        if prefix.upper() in cls.RULES:
            return cls.RULES[prefix.upper()]
            
        return cls.RULES.get(prefix, {
            'fee_type': 'fixed', 
            'fee': cls.DEFAULT_FUTURE_FEE, 
            'close_today_fee': None,
            'multiplier': cls.DEFAULT_MULTIPLIER, 
            'margin_rate': cls.DEFAULT_MARGIN_RATE
        })

    @classmethod
    def calculate_fee(cls, symbol: str, volume: float, price: float, is_open: bool = True, is_today: bool = False) -> float:
        """计算手续费 (基于名义价值)
        
        is_open: 是否为开仓
        is_today: 是否为平今仓 (仅在 is_open=False 时有效)
        """
        # 处理 symbol
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        
        # 1. 检查是否为证券 (股票、基金、债券)
        is_security = False
        is_etf = False
        is_bond = False
        
        if len(clean_symbol) == 6 and clean_symbol.isdigit():
            is_security = True
            # ETF/基金: 5xxxxx (沪), 1xxxxx (深)
            if clean_symbol.startswith(('5', '15', '16', '18')):
                is_etf = True
            # 可转债: 11xxxx (沪), 12xxxx (深)
            elif clean_symbol.startswith(('11', '12')):
                is_bond = True
        
        if is_security:
            # 证券交易费用计算
            # 股票: 1手 = 100股; ETF: 1手 = 100份; 债券: 1手 = 10张 (面值通常100)
            multiplier = 100
            if is_bond:
                multiplier = 10
                
            notional = price * volume * multiplier
            
            # 1. 券商佣金 (全佣)
            comm_rate = cls.STOCK_CONFIG['commission_rate']
            min_comm = cls.STOCK_CONFIG['min_commission']
            
            # ETF/可转债通常佣金更低且无最低5元限制 (免五)
            if is_etf or is_bond:
                comm_rate = min(comm_rate, 0.00005) # ETF 常用万0.5
                min_comm = 0.0 # 免五
                
            commission = max(notional * comm_rate, min_comm)
            
            # 2. 过户费 (买卖双边)
            # ETF/债券通常免过户费
            transfer_fee = 0.0
            if not (is_etf or is_bond):
                transfer_fee = notional * cls.STOCK_CONFIG['transfer_fee_rate']
            
            # 3. 印花税 (卖出单边)
            # ETF/债券免印花税
            stamp_duty = 0.0
            if not is_open and not (is_etf or is_bond):
                stamp_duty = notional * cls.STOCK_CONFIG['stamp_duty_rate']
                
            return round(commission + transfer_fee + stamp_duty, 2)
            
        # 2. 期货手续费计算
        rules = cls.get_rules(clean_symbol)
        multiplier = rules.get('multiplier', cls.DEFAULT_MULTIPLIER)
        notional = price * volume * multiplier
        
        # 固定金额手续费
        fixed_fee = 0.0
        if rules.get('fee_type') == 'fixed' or rules.get('fee'):
            fee = rules.get('fee', 0.0)
            if not is_open and is_today:
                fee = rules.get('close_today_fee', fee) if rules.get('close_today_fee') is not None else fee
            fixed_fee = fee * volume
        
        # 百分比手续费（包含交易所基础手续费）
        percent_fee = 0.0
        fee_rate = rules.get('fee_rate')
        if fee_rate:
            if not is_open and is_today:
                fee_rate = rules.get('close_today_fee_rate', fee_rate) if rules.get('close_today_fee_rate') is not None else fee_rate
            percent_fee = notional * fee_rate
        
        # 期货公司加收部分：成交额 × 万分之0.1（万分之0.01 = 0.000001）
        broker_addon_rate = 0.000001  # 期货公司加收万分之0.1
        broker_addon_fee = notional * broker_addon_rate if fee_rate else 0.0
        
        total_fee = fixed_fee + percent_fee + broker_addon_fee
        logger.info(f"计算手续费: symbol={symbol}, volume={volume}, price={price}, is_open={is_open}, is_today={is_today}, fixed_fee={fixed_fee}, percent_fee={percent_fee}, broker_addon_fee={broker_addon_fee}, total_fee={total_fee}")
        return round(total_fee, 2)

    @classmethod
    def calculate_margin(cls, symbol: str, volume: float, price: float) -> float:
        """计算保证金"""
        # 处理 symbol
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        
        # 证券 (股票、基金、债券) 保证金通常为 100%
        if len(clean_symbol) == 6 and clean_symbol.isdigit():
            multiplier = 100
            if clean_symbol.startswith(('11', '12')): # 可转债
                multiplier = 10
            return price * volume * multiplier
            
        rules = cls.get_rules(clean_symbol)
        return price * volume * rules['multiplier'] * rules['margin_rate']

    @classmethod
    def is_security(cls, symbol: str) -> bool:
        """判断是否为证券 (股票、基金、债券)"""
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        return len(clean_symbol) == 6 and clean_symbol.isdigit()

    @classmethod
    def get_multiplier(cls, symbol: str) -> int:
        """获取合约乘数"""
        # 处理 symbol
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        
        # 证券 (股票、基金、债券)
        if len(clean_symbol) == 6 and clean_symbol.isdigit():
            if clean_symbol.startswith(('11', '12')): # 可转债
                return 10
            return 100 # 股票/基金 1手=100股/份
            
        return cls.get_rules(clean_symbol)['multiplier']

    @classmethod
    def get_night_trading_hours(cls, symbol: str = None) -> tuple:
        """获取品种的夜盘交易时间配置
        
        Args:
            symbol: 品种代码，如 'ag', 'cu', 'rb' 等
            
        Returns:
            tuple: (夜盘开始小时, 夜盘结束小时) 或 None（无夜盘）
        """
        if symbol:
            clean_symbol = symbol.split('.')[-1].lower() if '.' in symbol else symbol.lower()
            prefix = clean_symbol[:2] if len(clean_symbol) >= 2 else clean_symbol
            if prefix in cls.NIGHT_TRADING_HOURS:
                return cls.NIGHT_TRADING_HOURS[prefix]
        return cls.DEFAULT_NIGHT_HOURS

    @classmethod
    def is_night_time_for_symbol(cls, symbol: str) -> bool:
        """判断当前是否处于指定品种的夜盘交易时间
        
        Args:
            symbol: 品种代码，如 'ag', 'cu', 'rb' 等
        """
        from datetime import datetime
        now = datetime.now()
        weekday = now.weekday()
        current_hour = now.hour + now.minute / 60.0
        
        # 周日全天不是夜盘
        if weekday == 6:
            return False
        
        # 周六只有02:30之前是夜盘延续
        if weekday == 5:
            if current_hour <= 2.5:
                return True
            return False
        
        night_hours = cls.get_night_trading_hours(symbol)
        if night_hours is None:
            return False
        
        start_hour, end_hour = night_hours
        
        if end_hour <= start_hour:
            if current_hour >= start_hour or current_hour <= end_hour:
                return True
        else:
            if start_hour <= current_hour <= end_hour:
                return True
        
        return False

    @classmethod
    def is_market_closed(cls, symbol: str = None) -> bool:
        """判断当前是否处于收盘时间（针对中国期货市场优化）

        规则：
        1. 周六、周日全天收盘
        2. 期货日盘交易时间：09:00-10:15, 10:30-11:30, 13:30-15:00
        3. 期货夜盘：周一到周四 21:00-次日2:30，周五 21:00 延续到周六 02:30
        4. 节假日暂不处理（需外部API或维护列表）
        """
        from datetime import datetime, time

        now = datetime.now()
        weekday = now.weekday()
        current_time = now.time()
        
        # 记录调试信息
        logger.debug(f"判断交易时间: 时间={now}, 星期={weekday}, 当前时间={current_time}")

        # 周五夜盘 21:00 开始（延续到周六02:30）
        if weekday == 4:  # 周五
            # 周五夜盘时间：21:00-次日2:30
            if current_time >= time(21, 0, 0) or current_time <= time(2, 30, 0):
                logger.debug("周五夜盘进行中")
                return False  # 周五夜盘进行中
            # 周五日盘交易时间
            if time(9, 0, 0) <= current_time < time(10, 15, 0):
                logger.debug("周五日盘进行中")
                return False
            if time(10, 30, 0) <= current_time <= time(11, 30, 0):
                logger.debug("周五日盘进行中")
                return False
            if time(13, 30, 0) <= current_time <= time(15, 0, 0):
                logger.debug("周五日盘进行中")
                return False
            logger.debug("周五非交易时间")
            return True  # 周五白天收盘

        # 周六凌晨（周五夜盘延续）
        if weekday == 5:  # 周六
            if current_time <= time(2, 30, 0):
                logger.debug("周五夜盘延续中")
                return False  # 周五夜盘还没结束
            logger.debug("周六非交易时间")
            return True  # 周六白天收盘

        # 周日全天收盘
        if weekday == 6:
            logger.debug("周日非交易时间")
            return True

        # 周一到周四
        if weekday in [0, 1, 2, 3]:
            # 日盘交易时间（所有品种统一）
            if time(9, 0, 0) <= current_time < time(10, 15, 0):
                logger.debug("周一到周四日盘进行中")
                return False
            if time(10, 30, 0) <= current_time <= time(11, 30, 0):
                logger.debug("周一到周四日盘进行中")
                return False
            if time(13, 30, 0) <= current_time <= time(15, 0, 0):
                logger.debug("周一到周四日盘进行中")
                return False
            
            # 夜盘交易时间（按品种判断）
            if cls.is_night_time_for_symbol(symbol):
                logger.debug(f"周一到周四{symbol}夜盘进行中")
                return False

        logger.debug("非交易时间")
        return True

    @classmethod
    def is_trading_time(cls, symbol: str = None) -> bool:
        """判断是否处于交易时间

        标准中国期货交易时间:
        - 日盘: 09:00 - 10:15, 10:30 - 11:30, 13:30 - 15:00
        - 夜盘: 不同品种时间不同
        """
        from datetime import datetime, time
        now = datetime.now()
        current_time = now.time()
        weekday = now.weekday()

        # 周五交易时间（日盘 + 夜盘，跨越午夜）
        if weekday == 4:  # 周五
            # 周五凌晨00:00-02:30是周五夜盘的延续
            if current_time <= time(2, 30, 0):
                return cls.is_night_time_for_symbol(symbol)
            # 周五晚上21:00之后开始夜盘
            if current_time >= time(21, 0, 0):
                return cls.is_night_time_for_symbol(symbol)
            # 周五日盘交易时间
            if time(9, 0) <= current_time < time(10, 15): return True  # 09:00 - 10:15
            if time(10, 30) <= current_time <= time(11, 30): return True  # 10:30 - 11:30
            if time(13, 30) <= current_time <= time(15, 0): return True  # 13:30 - 15:00
            return False

        # 周六凌晨（周五夜盘延续）
        if weekday == 5:  # 周六
            if current_time <= time(2, 30, 0):
                return True  # 周五夜盘还没结束
            return False  # 周六白天

        # 周日全天不交易
        if weekday == 6:  # 周日
            return False

        # 周一到周四
        # 日盘交易时间（所有品种统一）
        if time(9, 0) <= current_time < time(10, 15): return True  # 09:00 - 10:15
        if time(10, 30) <= current_time <= time(11, 30): return True  # 10:30 - 11:30
        if time(13, 30) <= current_time <= time(15, 0): return True  # 13:30 - 15:00
        
        # 夜盘交易时间（按品种判断）
        if cls.is_night_time_for_symbol(symbol):
            return True

        return False
    
    @classmethod
    def is_night_trading(cls, symbol: str = None) -> bool:
        """判断是否处于夜盘交易时间

        中国期货夜盘交易时间:
        - 周五夜盘：21:00开盘，各品种按不同时间收盘
        - 周一到周四：各品种按配置的时间收盘
        """
        from datetime import datetime, time
        now = datetime.now()
        current_time = now.time()
        weekday = now.weekday()

        # 周五夜盘：21:00开盘，延续到周六凌晨02:30
        if weekday == 4:  # 周五
            # 周五凌晨00:00-02:30是周五夜盘的延续
            if current_time <= time(2, 30, 0):
                return cls.is_night_time_for_symbol(symbol)
            # 周五晚上21:00之后开始夜盘
            if current_time >= time(21, 0, 0):
                # 周五各品种夜盘收盘时间不同，按品种判断
                return cls.is_night_time_for_symbol(symbol)
            return False

        # 周六凌晨（周五夜盘延续到02:30）
        if weekday == 5:  # 周六
            if current_time <= time(2, 30, 0):
                return True  # 周五夜盘还没结束
            return False  # 周六白天

        # 周一到周四夜盘交易时间（按品种判断）
        if weekday in [0, 1, 2, 3]:
            return cls.is_night_time_for_symbol(symbol)

        # 周日无夜盘
        return False
    
    @classmethod
    def get_price_limit(cls, symbol: str, previous_close: float) -> Dict[str, float]:
        """获取涨跌停板价格
        
        Args:
            symbol: 品种代码
            previous_close: 前收盘价
            
        Returns:
            Dict[str, float]: 包含涨停价和跌停价的字典
        """
        # 处理 symbol
        clean_symbol = symbol.split('.')[-1] if '.' in symbol else symbol
        
        # 证券 (股票、基金、债券)
        if len(clean_symbol) == 6 and clean_symbol.isdigit():
            # 科创板和创业板 (涨跌幅限制 ±20%)
            if clean_symbol.startswith('688') or clean_symbol.startswith('300'):
                limit = 0.2
            # 北交所 (涨跌幅限制 ±30%)
            elif clean_symbol.startswith('8'):
                limit = 0.3
            # 其他股票 (涨跌幅限制 ±10%)
            else:
                limit = 0.1
            
            # ST股票 (涨跌幅限制 ±5%)
            # 这里简化处理，实际需要根据股票名称判断
            # 假设symbol不包含ST信息，默认为非ST
            
            upper_price = previous_close * (1 + limit)
            lower_price = previous_close * (1 - limit)
            
            # 价格精度处理
            if previous_close >= 10:
                return {
                    'upper_limit': round(upper_price, 2),
                    'lower_limit': round(lower_price, 2)
                }
            else:
                return {
                    'upper_limit': round(upper_price, 3),
                    'lower_limit': round(lower_price, 3)
                }
        
        # 期货 (不同品种涨跌幅限制不同)
        # 这里简化处理，实际需要根据具体品种设置
        rules = cls.get_rules(clean_symbol)
        # 默认涨跌幅限制 ±4%
        limit = 0.04
        
        upper_price = previous_close * (1 + limit)
        lower_price = previous_close * (1 - limit)
        
        return {
            'upper_limit': round(upper_price, 2),
            'lower_limit': round(lower_price, 2)
        }
    
    @classmethod
    def is_price_valid(cls, symbol: str, price: float, previous_close: float) -> bool:
        """检查价格是否在涨跌停板范围内
        
        Args:
            symbol: 品种代码
            price: 当前价格
            previous_close: 前收盘价
            
        Returns:
            bool: 价格是否有效
        """
        if previous_close <= 0:
            return True
        
        price_limit = cls.get_price_limit(symbol, previous_close)
        upper_limit = price_limit['upper_limit']
        lower_limit = price_limit['lower_limit']
        
        return lower_limit <= price <= upper_limit
