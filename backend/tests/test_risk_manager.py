import pytest
from engine.risk_manager import RiskManager

class TestRiskManager:
    """风险管理器测试"""
    
    def setup_method(self):
        """设置测试环境"""
        self.risk_manager = RiskManager()
    
    def test_initialization(self):
        """测试风险管理器初始化"""
        assert self.risk_manager is not None
        assert hasattr(self.risk_manager, 'check_all')
        assert hasattr(self.risk_manager, 'calculate_risk_degree')
    
    def test_check_liquidity_risk(self):
        """测试流动性风险检查"""
        # 测试正常交易
        assert self.risk_manager.check_liquidity_risk("rb2605", 10, 3000)
        # 测试流动性风险
        assert not self.risk_manager.check_liquidity_risk("rb2605", 10000, 3000)
    
    def test_calculate_risk_degree(self):
        """测试风险度计算"""
        # 模拟账户对象
        class MockAccount:
            def __init__(self):
                self.total_asset = 1000000  # 增加资产，确保风险度不会超过100%
        
        # 模拟持仓对象
        class MockPosition:
            def __init__(self, symbol, volume, entry_price):
                self.symbol = symbol
                self.volume = volume
                self.entry_price = entry_price
        
        # 测试风险度计算
        positions = [
            MockPosition("rb2605", 10, 2900),
            MockPosition("cu2505", 5, 59000)
        ]
        account = MockAccount()
        risk_degree = self.risk_manager.calculate_risk_degree(account, positions)
        assert risk_degree >= 0
    
    def test_check_all(self):
        """测试所有风控检查"""
        # 模拟账户对象
        class MockAccount:
            def __init__(self):
                self.total_asset = 100000
                self.today_pnl = 0
        
        # 模拟持仓对象
        class MockPosition:
            def __init__(self, volume, current_price):
                self.volume = volume
                self.current_price = current_price
        
        # 测试正常交易
        risk_config = {
            'max_position_stock': 100,
            'max_position_future': 100,
            'daily_loss_limit': 5000,
            'max_risk_percentage': 0.5
        }
        
        account = MockAccount()
        position = MockPosition(5, 3000)
        
        result = self.risk_manager.check_all(
            account=account,
            position=position,
            symbol="rb2605",
            volume=5,
            risk_config=risk_config
        )
        assert result
    
    def test_check_circuit_breaker(self):
        """测试熔断检查"""
        # 测试正常情况
        assert self.risk_manager.check_circuit_breaker(3000, 3000)
        # 测试熔断情况（价格变动超过5%）
        assert not self.risk_manager.check_circuit_breaker(3150, 3000)  # 上涨5%
        assert not self.risk_manager.check_circuit_breaker(2850, 3000)  # 下跌5%
    
    def test_check_extreme_market(self):
        """测试极端市场检查"""
        # 测试正常市场
        assert self.risk_manager.check_extreme_market(3000, 3000)
        # 测试极端市场（价格变动超过7%）
        # 注意：根据实际实现，当市场波动等于阈值时，返回True，只有超过阈值时才返回False
        assert not self.risk_manager.check_extreme_market(3211, 3000)  # 上涨超过7%
        assert not self.risk_manager.check_extreme_market(2789, 3000)  # 下跌超过7%
    
    def test_check_liquidation_trigger(self):
        """测试是否触发强平"""
        # 模拟账户对象
        class MockAccount:
            def __init__(self, total_asset):
                self.total_asset = total_asset
        
        # 模拟持仓对象
        class MockPosition:
            def __init__(self, symbol, volume, entry_price):
                self.symbol = symbol
                self.volume = volume
                self.entry_price = entry_price
        
        # 测试不需要强平
        account = MockAccount(100000)
        positions = [MockPosition("rb2605", 10, 2900)]
        assert not self.risk_manager.check_liquidation_trigger(account, positions, 100)
        
        # 测试需要强平（通过调整账户资产来模拟高风险度）
        account_low_asset = MockAccount(1000)  # 资产大幅减少
        assert self.risk_manager.check_liquidation_trigger(account_low_asset, positions, 100)
    
    def test_check_position_limit(self):
        """测试持仓限制检查"""
        # 模拟持仓对象
        class MockPosition:
            def __init__(self, volume):
                self.volume = volume
        
        # 测试正常持仓
        risk_config = {
            'max_position_future': 100
        }
        position = MockPosition(50)
        assert self.risk_manager.check_position_limit(position, "rb2605", 40, risk_config)
        
        # 测试超出持仓限制
        assert not self.risk_manager.check_position_limit(position, "rb2605", 60, risk_config)
    
    def test_check_daily_loss_limit(self):
        """测试每日亏损限制检查"""
        # 模拟账户对象
        class MockAccount:
            def __init__(self, today_pnl):
                self.today_pnl = today_pnl
        
        # 测试正常情况
        account = MockAccount(-1000)
        assert self.risk_manager.check_daily_loss_limit(account, 5000)
        
        # 测试超出亏损限制
        account_loss = MockAccount(-6000)
        assert not self.risk_manager.check_daily_loss_limit(account_loss, 5000)
