"""
品种特性管理器
管理期货和股票品种的基础特性和交易规则
"""
import logging
from typing import Optional, Dict, List
from sqlalchemy.orm import Session
from app.models.instrument import Instrument

logger = logging.getLogger(__name__)


class InstrumentManager:
    """品种特性管理器"""
    
    # 常见期货品种基础数据
    DEFAULT_INSTRUMENTS = {
        # 上海期货交易所
        'au': {'name': '黄金', 'exchange': 'SHFE', 'multiplier': 1000, 'price_tick': 0.02, 
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'metal', 'volatility_level': 'medium'},
        'ag': {'name': '白银', 'exchange': 'SHFE', 'multiplier': 15, 'price_tick': 1,
               'margin_rate': 0.19, 'limit_up_down': 0.17, 'category': 'metal', 'volatility_level': 'high'},
        'cu': {'name': '铜', 'exchange': 'SHFE', 'multiplier': 5, 'price_tick': 10,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'metal', 'volatility_level': 'medium'},
        'al': {'name': '铝', 'exchange': 'SHFE', 'multiplier': 5, 'price_tick': 5,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'metal', 'volatility_level': 'medium'},
        'zn': {'name': '锌', 'exchange': 'SHFE', 'multiplier': 5, 'price_tick': 5,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'metal', 'volatility_level': 'medium'},
        'ni': {'name': '镍', 'exchange': 'SHFE', 'multiplier': 1, 'price_tick': 10,
               'margin_rate': 0.12, 'limit_up_down': 0.12, 'category': 'metal', 'volatility_level': 'high'},
        'sn': {'name': '锡', 'exchange': 'SHFE', 'multiplier': 1, 'price_tick': 10,
               'margin_rate': 0.12, 'limit_up_down': 0.12, 'category': 'metal', 'volatility_level': 'high'},
        'rb': {'name': '螺纹钢', 'exchange': 'SHFE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.06, 'category': 'construction', 'volatility_level': 'medium'},
        'hc': {'name': '热轧卷板', 'exchange': 'SHFE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.06, 'category': 'construction', 'volatility_level': 'medium'},
        'fu': {'name': '燃料油', 'exchange': 'SHFE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'energy', 'volatility_level': 'high',
               'has_night_session': True, 'night_session_start': '21:00', 'night_session_end': '23:00'},
        'bu': {'name': '沥青', 'exchange': 'SHFE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'energy', 'volatility_level': 'high'},
        'ru': {'name': '天然橡胶', 'exchange': 'SHFE', 'multiplier': 10, 'price_tick': 5,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'agriculture', 'volatility_level': 'high'},
        
        # 大连商品交易所
        'a': {'name': '豆一', 'exchange': 'DCE', 'multiplier': 10, 'price_tick': 1,
              'margin_rate': 0.08, 'limit_up_down': 0.06, 'category': 'agriculture', 'volatility_level': 'low'},
        'b': {'name': '豆二', 'exchange': 'DCE', 'multiplier': 10, 'price_tick': 1,
              'margin_rate': 0.08, 'limit_up_down': 0.06, 'category': 'agriculture', 'volatility_level': 'low'},
        'c': {'name': '玉米', 'exchange': 'DCE', 'multiplier': 10, 'price_tick': 1,
              'margin_rate': 0.08, 'limit_up_down': 0.06, 'category': 'agriculture', 'volatility_level': 'low'},
        'cs': {'name': '玉米淀粉', 'exchange': 'DCE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.08, 'limit_up_down': 0.06, 'category': 'agriculture', 'volatility_level': 'low'},
        'i': {'name': '铁矿石', 'exchange': 'DCE', 'multiplier': 100, 'price_tick': 0.5,
              'margin_rate': 0.13, 'limit_up_down': 0.11, 'category': 'raw_material', 'volatility_level': 'high'},
        'j': {'name': '焦炭', 'exchange': 'DCE', 'multiplier': 100, 'price_tick': 0.5,
              'margin_rate': 0.12, 'limit_up_down': 0.1, 'category': 'energy', 'volatility_level': 'high'},
        'jm': {'name': '焦煤', 'exchange': 'DCE', 'multiplier': 60, 'price_tick': 0.5,
               'margin_rate': 0.14, 'limit_up_down': 0.1, 'category': 'energy', 'volatility_level': 'high'},
        'l': {'name': '聚乙烯', 'exchange': 'DCE', 'multiplier': 5, 'price_tick': 1,
              'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'chemical', 'volatility_level': 'medium'},
        'm': {'name': '豆粕', 'exchange': 'DCE', 'multiplier': 10, 'price_tick': 1,
              'margin_rate': 0.08, 'limit_up_down': 0.06, 'category': 'agriculture', 'volatility_level': 'medium'},
        'p': {'name': '棕榈油', 'exchange': 'DCE', 'multiplier': 10, 'price_tick': 2,
              'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'agriculture', 'volatility_level': 'high'},
        'pp': {'name': '聚丙烯', 'exchange': 'DCE', 'multiplier': 5, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'chemical', 'volatility_level': 'medium'},
        'v': {'name': 'PVC', 'exchange': 'DCE', 'multiplier': 5, 'price_tick': 1,
              'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'chemical', 'volatility_level': 'medium'},
        'y': {'name': '豆油', 'exchange': 'DCE', 'multiplier': 10, 'price_tick': 2,
              'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'agriculture', 'volatility_level': 'medium'},
        'eg': {'name': '乙二醇', 'exchange': 'DCE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'chemical', 'volatility_level': 'medium'},
        
        # 郑州商品交易所
        'CF': {'name': '棉花', 'exchange': 'CZCE', 'multiplier': 5, 'price_tick': 5,
               'margin_rate': 0.1, 'limit_up_down': 0.06, 'category': 'agriculture', 'volatility_level': 'medium'},
        'CY': {'name': '棉纱', 'exchange': 'CZCE', 'multiplier': 5, 'price_tick': 5,
               'margin_rate': 0.1, 'limit_up_down': 0.06, 'category': 'agriculture', 'volatility_level': 'medium'},
        'FG': {'name': '玻璃', 'exchange': 'CZCE', 'multiplier': 20, 'price_tick': 1,
               'margin_rate': 0.12, 'limit_up_down': 0.1, 'category': 'construction', 'volatility_level': 'high'},
        'MA': {'name': '甲醇', 'exchange': 'CZCE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.09, 'category': 'chemical', 'volatility_level': 'high'},
        'SA': {'name': '纯碱', 'exchange': 'CZCE', 'multiplier': 20, 'price_tick': 1,
               'margin_rate': 0.12, 'limit_up_down': 0.1, 'category': 'chemical', 'volatility_level': 'high'},
        'SF': {'name': '硅铁', 'exchange': 'CZCE', 'multiplier': 5, 'price_tick': 2,
               'margin_rate': 0.12, 'limit_up_down': 0.1, 'category': 'metal', 'volatility_level': 'high'},
        'SM': {'name': '锰硅', 'exchange': 'CZCE', 'multiplier': 5, 'price_tick': 2,
               'margin_rate': 0.12, 'limit_up_down': 0.1, 'category': 'metal', 'volatility_level': 'high'},
        'SR': {'name': '白糖', 'exchange': 'CZCE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.06, 'category': 'agriculture', 'volatility_level': 'medium'},
        'TA': {'name': 'PTA', 'exchange': 'CZCE', 'multiplier': 5, 'price_tick': 2,
               'margin_rate': 0.1, 'limit_up_down': 0.09, 'category': 'chemical', 'volatility_level': 'medium'},
        'UR': {'name': '尿素', 'exchange': 'CZCE', 'multiplier': 20, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.07, 'category': 'chemical', 'volatility_level': 'medium'},
        
        # 广州期货交易所
        'lc': {'name': '碳酸锂', 'exchange': 'GFEX', 'multiplier': 1, 'price_tick': 50,
               'margin_rate': 0.17, 'limit_up_down': 0.15, 'category': 'new_energy', 'volatility_level': 'high'},
        'si': {'name': '工业硅', 'exchange': 'GFEX', 'multiplier': 5, 'price_tick': 5,
               'margin_rate': 0.12, 'limit_up_down': 0.08, 'category': 'new_energy', 'volatility_level': 'high'},
        
        # 上海国际能源交易中心
        'sc': {'name': '原油', 'exchange': 'INE', 'multiplier': 1000, 'price_tick': 0.1,
               'margin_rate': 0.15, 'limit_up_down': 0.13, 'category': 'energy', 'volatility_level': 'high',
               'has_night_session': True, 'night_session_start': '21:00', 'night_session_end': '02:30'},
        'lu': {'name': '低硫燃料油', 'exchange': 'INE', 'multiplier': 10, 'price_tick': 1,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'energy', 'volatility_level': 'high',
               'has_night_session': True, 'night_session_start': '21:00', 'night_session_end': '23:00'},
        'bc': {'name': '国际铜', 'exchange': 'INE', 'multiplier': 5, 'price_tick': 10,
               'margin_rate': 0.1, 'limit_up_down': 0.08, 'category': 'metal', 'volatility_level': 'medium'},
    }
    
    def __init__(self, db: Session):
        """初始化品种特性管理器
        
        Args:
            db: 数据库会话
        """
        self.db = db
    
    def initialize_default_instruments(self):
        """初始化默认品种数据"""
        def _vol_to_int(v):
            if isinstance(v, int):
                return v
            if not v:
                return 2
            s = str(v).lower()
            if s == "low":
                return 1
            if s == "high":
                return 3
            return 2

        for symbol, data in self.DEFAULT_INSTRUMENTS.items():
            # 检查是否已存在
            existing = self.db.query(Instrument).filter(Instrument.symbol == symbol).first()
            if not existing:
                instrument = Instrument(
                    symbol=symbol,
                    name=data['name'],
                    exchange=data['exchange'],
                    multiplier=data.get('multiplier', 1.0),
                    min_price=data.get('price_tick', 0.01),
                    margin_rate=data.get('margin_rate', 0.1),
                    limit_up_down=data.get('limit_up_down', 0.1),
                    has_night_session=data.get('has_night_session', False),
                    volatility_level=_vol_to_int(data.get('volatility_level', 'medium')),
                    is_active=True
                )
                self.db.add(instrument)
                logger.info(f"添加品种: {symbol} - {data['name']}")
        
        self.db.commit()
        logger.info("品种特性数据库初始化完成")
    
    def get_instrument(self, symbol: str) -> Optional[Instrument]:
        """获取品种信息
        
        Args:
            symbol: 品种代码
            
        Returns:
            品种对象或None
        """
        return self.db.query(Instrument).filter(
            Instrument.symbol == symbol,
            Instrument.is_active == True
        ).first()
    
    def get_instruments_by_exchange(self, exchange: str) -> List[Instrument]:
        """根据交易所获取品种列表
        
        Args:
            exchange: 交易所代码
            
        Returns:
            品种列表
        """
        return self.db.query(Instrument).filter(
            Instrument.exchange == exchange,
            Instrument.is_active == True
        ).all()
    
    def get_instruments_by_category(self, category: str) -> List[Instrument]:
        """根据类别获取品种列表
        
        Args:
            category: 品种类别
            
        Returns:
            品种列表
        """
        symbols = [s for s, d in self.DEFAULT_INSTRUMENTS.items() if d.get("category") == category]
        if not symbols:
            return []
        return self.db.query(Instrument).filter(
            Instrument.symbol.in_(symbols),
            Instrument.is_active == True
        ).all()
    
    def get_instruments_by_volatility(self, level: str) -> List[Instrument]:
        """根据波动性等级获取品种列表
        
        Args:
            level: 波动性等级 (low/medium/high)
            
        Returns:
            品种列表
        """
        def _vol_to_int(v):
            if isinstance(v, int):
                return v
            if not v:
                return 2
            s = str(v).lower()
            if s == "low":
                return 1
            if s == "high":
                return 3
            return 2

        return self.db.query(Instrument).filter(
            Instrument.volatility_level == _vol_to_int(level),
            Instrument.is_active == True
        ).all()
    
    def get_margin_requirement(self, symbol: str, price: float, volume: float) -> float:
        """计算保证金需求
        
        Args:
            symbol: 品种代码
            price: 价格
            volume: 数量
            
        Returns:
            保证金金额
        """
        instrument = self.get_instrument(symbol)
        if not instrument:
            # 默认保证金计算
            return price * volume * 0.1
        
        return price * volume * instrument.multiplier * instrument.margin_rate
    
    def get_contract_value(self, symbol: str, price: float, volume: float) -> float:
        """计算合约价值
        
        Args:
            symbol: 品种代码
            price: 价格
            volume: 数量
            
        Returns:
            合约价值
        """
        instrument = self.get_instrument(symbol)
        if not instrument:
            return price * volume
        
        return price * volume * instrument.multiplier
    
    def get_price_tick(self, symbol: str) -> float:
        """获取最小变动价位
        
        Args:
            symbol: 品种代码
            
        Returns:
            最小变动价位
        """
        instrument = self.get_instrument(symbol)
        if not instrument:
            return 0.01
        
        return instrument.min_price
    
    def get_limit_price(self, symbol: str, base_price: float, direction: str = 'up') -> float:
        """计算涨跌停价格
        
        Args:
            symbol: 品种代码
            base_price: 基准价格
            direction: 方向 (up/down)
            
        Returns:
            涨跌停价格
        """
        instrument = self.get_instrument(symbol)
        if not instrument:
            limit_rate = 0.1
        else:
            limit_rate = instrument.limit_up_down
        
        if direction == 'up':
            return base_price * (1 + limit_rate)
        else:
            return base_price * (1 - limit_rate)
    
    def is_night_session(self, symbol: str) -> bool:
        """检查品种是否有夜盘
        
        Args:
            symbol: 品种代码
            
        Returns:
            是否有夜盘
        """
        instrument = self.get_instrument(symbol)
        if not instrument:
            return False
        
        return instrument.has_night_session
    
    def get_all_active_instruments(self) -> List[Instrument]:
        """获取所有活跃品种
        
        Returns:
            品种列表
        """
        return self.db.query(Instrument).filter(
            Instrument.is_active == True
        ).all()
    
    def update_instrument(self, symbol: str, **kwargs) -> bool:
        """更新品种信息
        
        Args:
            symbol: 品种代码
            **kwargs: 要更新的字段
            
        Returns:
            是否更新成功
        """
        instrument = self.get_instrument(symbol)
        if not instrument:
            logger.warning(f"品种不存在: {symbol}")
            return False
        
        for key, value in kwargs.items():
            if hasattr(instrument, key):
                setattr(instrument, key, value)
        
        self.db.commit()
        logger.info(f"更新品种信息: {symbol}")
        return True
