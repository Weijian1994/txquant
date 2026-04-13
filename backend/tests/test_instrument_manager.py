"""
品种特性管理器测试
"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.instrument import Instrument
from engine.instrument_manager import InstrumentManager

# 使用内存数据库进行测试
TEST_DATABASE_URL = "sqlite:///:memory:"


class TestInstrumentManager:
    """品种特性管理器测试"""
    
    def setup_method(self):
        """设置测试环境"""
        # 创建内存数据库
        self.engine = create_engine(TEST_DATABASE_URL)
        Instrument.__table__.create(bind=self.engine)
        
        # 创建会话
        SessionLocal = sessionmaker(bind=self.engine)
        self.db = SessionLocal()
        
        # 创建管理器
        self.manager = InstrumentManager(self.db)
    
    def teardown_method(self):
        """清理测试环境"""
        self.db.close()
    
    def test_initialization(self):
        """测试初始化"""
        assert self.manager is not None
        assert self.manager.db is not None
    
    def test_initialize_default_instruments(self):
        """测试初始化默认品种数据"""
        # 初始化数据
        self.manager.initialize_default_instruments()
        
        # 验证数据已导入
        count = self.db.query(Instrument).count()
        assert count > 0
        assert count == len(self.manager.DEFAULT_INSTRUMENTS)
    
    def test_get_instrument(self):
        """测试获取品种信息"""
        # 先初始化数据
        self.manager.initialize_default_instruments()
        
        # 测试获取存在的品种
        instrument = self.manager.get_instrument('rb')
        assert instrument is not None
        assert instrument.symbol == 'rb'
        assert instrument.name == '螺纹钢'
        assert instrument.exchange == 'SHFE'
        
        # 测试获取不存在的品种
        instrument = self.manager.get_instrument('nonexistent')
        assert instrument is None
    
    def test_get_instruments_by_exchange(self):
        """测试根据交易所获取品种"""
        self.manager.initialize_default_instruments()
        
        # 测试获取上期所品种
        instruments = self.manager.get_instruments_by_exchange('SHFE')
        assert len(instruments) > 0
        for inst in instruments:
            assert inst.exchange == 'SHFE'
        
        # 测试获取不存在的交易所
        instruments = self.manager.get_instruments_by_exchange('NONEXISTENT')
        assert len(instruments) == 0
    
    def test_get_instruments_by_category(self):
        """测试根据类别获取品种"""
        self.manager.initialize_default_instruments()
        
        # 测试获取金属类品种
        instruments = self.manager.get_instruments_by_category('metal')
        assert len(instruments) > 0
        expected = {s for s, d in self.manager.DEFAULT_INSTRUMENTS.items() if d.get("category") == "metal"}
        for inst in instruments:
            assert inst.symbol in expected
    
    def test_get_instruments_by_volatility(self):
        """测试根据波动性获取品种"""
        self.manager.initialize_default_instruments()
        
        # 测试获取高波动性品种
        instruments = self.manager.get_instruments_by_volatility('high')
        assert len(instruments) > 0
        for inst in instruments:
            assert inst.volatility_level == 3
    
    def test_get_margin_requirement(self):
        """测试计算保证金"""
        self.manager.initialize_default_instruments()
        
        # 测试螺纹钢保证金计算
        margin = self.manager.get_margin_requirement('rb', 3500, 1)
        # 螺纹钢: 3500 * 1 * 10 * 0.1 = 3500
        assert margin > 0
        assert margin == 3500.0  # 3500 * 1 * 10 * 0.1
        
        # 测试不存在的品种（使用默认值）
        margin = self.manager.get_margin_requirement('nonexistent', 1000, 1)
        assert margin == 100.0  # 1000 * 1 * 0.1
    
    def test_get_contract_value(self):
        """测试计算合约价值"""
        self.manager.initialize_default_instruments()
        
        # 测试螺纹钢合约价值
        value = self.manager.get_contract_value('rb', 3500, 1)
        assert value == 35000.0  # 3500 * 1 * 10
        
        # 测试不存在的品种
        value = self.manager.get_contract_value('nonexistent', 1000, 1)
        assert value == 1000.0  # 1000 * 1
    
    def test_get_price_tick(self):
        """测试获取最小变动价位"""
        self.manager.initialize_default_instruments()
        
        # 测试螺纹钢最小变动价位
        tick = self.manager.get_price_tick('rb')
        assert tick == 1.0
        
        # 测试黄金最小变动价位
        tick = self.manager.get_price_tick('au')
        assert tick == 0.02
        
        # 测试不存在的品种（使用默认值）
        tick = self.manager.get_price_tick('nonexistent')
        assert tick == 0.01
    
    def test_get_limit_price(self):
        """测试计算涨跌停价格"""
        self.manager.initialize_default_instruments()
        
        # 测试螺纹钢涨停价
        limit_up = self.manager.get_limit_price('rb', 3500, 'up')
        assert limit_up == 3710.0  # 3500 * 1.06
        
        # 测试螺纹钢跌停价
        limit_down = self.manager.get_limit_price('rb', 3500, 'down')
        assert limit_down == 3290.0  # 3500 * 0.94
    
    def test_is_night_session(self):
        """测试检查是否有夜盘"""
        self.manager.initialize_default_instruments()
        
        # 测试原油有夜盘
        has_night = self.manager.is_night_session('sc')
        assert has_night is True
        
        # 测试螺纹钢没有夜盘
        has_night = self.manager.is_night_session('rb')
        assert has_night is False
        
        # 测试不存在的品种
        has_night = self.manager.is_night_session('nonexistent')
        assert has_night is False
    
    def test_get_all_active_instruments(self):
        """测试获取所有活跃品种"""
        self.manager.initialize_default_instruments()
        
        instruments = self.manager.get_all_active_instruments()
        assert len(instruments) == len(self.manager.DEFAULT_INSTRUMENTS)
    
    def test_update_instrument(self):
        """测试更新品种信息"""
        self.manager.initialize_default_instruments()
        
        # 更新螺纹钢保证金率
        success = self.manager.update_instrument('rb', margin_rate=0.15)
        assert success is True
        
        # 验证更新成功
        instrument = self.manager.get_instrument('rb')
        assert instrument.margin_rate == 0.15
        
        # 测试更新不存在的品种
        success = self.manager.update_instrument('nonexistent', margin_rate=0.15)
        assert success is False
