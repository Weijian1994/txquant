import pytest
from datetime import datetime, timedelta
from engine.delivery_month_manager import DeliveryMonthManager

class TestDeliveryMonthManager:
    """交割月管理器测试"""
    
    def setup_method(self):
        """设置测试环境"""
        self.manager = DeliveryMonthManager()
    
    def test_initialization(self):
        """测试交割月管理器初始化"""
        assert self.manager is not None
        assert hasattr(self.manager, 'check_delivery_month')
        assert hasattr(self.manager, 'get_exchange')
        assert hasattr(self.manager, 'should_close_before_delivery')
        assert self.manager.is_natural_person is True
    
    def test_get_exchange_shfe(self):
        """测试获取上海期货交易所"""
        # 螺纹钢
        assert self.manager.get_exchange('rb2605') == 'SHFE'
        assert self.manager.get_exchange('RB2605') == 'SHFE'
        # 铜
        assert self.manager.get_exchange('cu2606') == 'SHFE'
        # 燃料油
        assert self.manager.get_exchange('fu2607') == 'SHFE'
    
    def test_get_exchange_dce(self):
        """测试获取大连商品交易所"""
        # 豆一
        assert self.manager.get_exchange('a2605') == 'DCE'
        assert self.manager.get_exchange('A2605') == 'DCE'
        # 豆粕
        assert self.manager.get_exchange('m2606') == 'DCE'
    
    def test_get_exchange_czce(self):
        """测试获取郑州商品交易所"""
        # 棉花
        assert self.manager.get_exchange('CF2605') == 'CZCE'
        # 白糖
        assert self.manager.get_exchange('SR2606') == 'CZCE'
        # PTA
        assert self.manager.get_exchange('TA2607') == 'CZCE'
    
    def test_get_exchange_gfex(self):
        """测试获取广州期货交易所"""
        # 碳酸锂
        assert self.manager.get_exchange('lc2605') == 'GFEX'
        # 工业硅
        assert self.manager.get_exchange('si2606') == 'GFEX'
    
    def test_get_exchange_ine(self):
        """测试获取上海国际能源交易中心"""
        # 原油
        assert self.manager.get_exchange('sc2605') == 'INE'
        # 低硫燃料油
        assert self.manager.get_exchange('lu2606') == 'INE'
        # 国际铜
        assert self.manager.get_exchange('bc2607') == 'INE'
    
    def test_get_exchange_unknown(self):
        """测试获取未知交易所"""
        assert self.manager.get_exchange('unknown2605') is None
        assert self.manager.get_exchange('') is None
    
    def test_parse_contract_month(self):
        """测试解析合约月份"""
        # 标准格式 rb2605 -> 2026年5月
        year, month = self.manager.parse_contract_month('rb2605')
        assert year == 2026
        assert month == 5
        
        # 大写格式 RB2605
        year, month = self.manager.parse_contract_month('RB2605')
        assert year == 2026
        assert month == 5
        
        # 完整年份格式 rb202605
        year, month = self.manager.parse_contract_month('rb202605')
        assert year == 2026
        assert month == 5
        
        # 12月格式 rb2612
        year, month = self.manager.parse_contract_month('rb2612')
        assert year == 2026
        assert month == 12
    
    def test_parse_contract_month_invalid(self):
        """测试解析无效合约月份"""
        # 太短
        assert self.manager.parse_contract_month('rb26') is None
        # 无效月份
        assert self.manager.parse_contract_month('rb2613') is None
        # 空字符串
        assert self.manager.parse_contract_month('') is None
    
    def test_should_close_before_delivery_dce(self):
        """测试大商所品种是否应该在交割月前平仓"""
        self.manager.is_natural_person = True
        
        # 测试豆一合约（大商所）
        should_close, reason = self.manager.should_close_before_delivery('a2605')
        # 注意：这个测试会受到当前日期影响，所以不做具体断言
        # 只是验证方法能正常调用
        assert isinstance(should_close, bool)
        assert isinstance(reason, str)
    
    def test_should_close_before_delivery_not_natural(self):
        """测试法人客户是否应该在交割月前平仓"""
        self.manager.is_natural_person = False
        
        # 法人客户可以进入交割月
        should_close, reason = self.manager.should_close_before_delivery('a2605')
        assert should_close is False
        assert '法人' in reason
    
    def test_should_close_before_delivery_shfe(self):
        """测试上期所品种是否应该在交割月前平仓"""
        self.manager.is_natural_person = True
        
        # 上期所品种可以进入交割月
        should_close, reason = self.manager.should_close_before_delivery('rb2605')
        assert should_close is False
        assert '该交易所品种可进入交割月' in reason
    
    def test_should_adjust_to_integer_multiple_fu(self):
        """测试燃料油是否需要调整为整数倍"""
        # 燃料油需要调整为10手的整数倍
        should_adjust, suggested, reason = self.manager.should_adjust_to_integer_multiple('fu2605', 15)
        assert should_adjust is True
        assert suggested == 10  # 向下取整为10
        assert '10手' in reason
    
    def test_should_adjust_to_integer_multiple_fu_valid(self):
        """测试燃料油整数倍持仓"""
        # 10手的整数倍
        should_adjust, suggested, reason = self.manager.should_adjust_to_integer_multiple('fu2605', 10)
        assert should_adjust is False
        assert suggested == 10
        assert '已是整数倍' in reason
    
    def test_should_adjust_to_integer_multiple_normal(self):
        """测试普通品种是否需要调整为整数倍"""
        # 普通品种无需调整
        should_adjust, suggested, reason = self.manager.should_adjust_to_integer_multiple('rb2605', 15)
        assert should_adjust is False
        assert suggested == 15
        assert '普通品种无需调整' in reason
    
    def test_should_adjust_to_integer_multiple_unknown(self):
        """测试未知品种是否需要调整为整数倍"""
        should_adjust, suggested, reason = self.manager.should_adjust_to_integer_multiple('unknown2605', 15)
        assert should_adjust is False
        assert suggested == 15
        assert '无法识别交易所' in reason
    
    def test_check_delivery_month_rb(self):
        """测试螺纹钢（上期所）交割月检查"""
        result = self.manager.check_delivery_month('rb2605', 5)
        assert result['symbol'] == 'rb2605'
        assert result['exchange'] == 'SHFE'
        assert result['should_close'] is False
        assert result['should_adjust'] is False
    
    def test_check_delivery_month_a(self):
        """测试豆一（大商所）交割月检查"""
        result = self.manager.check_delivery_month('a2605', 5)
        assert result['symbol'] == 'a2605'
        assert result['exchange'] == 'DCE'
        # should_close 取决于当前日期，所以不做具体断言
        assert isinstance(result['should_close'], bool)
        assert result['should_adjust'] is False
    
    def test_check_delivery_month_fu(self):
        """测试燃料油交割月检查"""
        result = self.manager.check_delivery_month('fu2605', 15)
        assert result['symbol'] == 'fu2605'
        assert result['exchange'] == 'SHFE'
        assert result['should_adjust'] is True
        assert result['suggested_volume'] == 10
    
    def test_check_delivery_month_warning(self):
        """测试交割月预警"""
        # 这个测试也会受到当前日期影响
        result = self.manager.check_delivery_month('a2605', 5)
        assert isinstance(result['is_warning'], bool)
        assert isinstance(result['warning_days'], int)
        assert result['warning_days'] >= 0
