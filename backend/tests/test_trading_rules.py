import pytest
from app.services.trading_rules import TradingRules

class TestTradingRules:
    """交易规则测试"""
    
    def test_get_exchange_prefix(self):
        assert TradingRules.get_exchange_prefix("rb2605") == "SHFE"
        assert TradingRules.get_exchange_prefix("i2609") == "DCE"
        assert TradingRules.get_exchange_prefix("FG2609") == "CZCE"
        assert TradingRules.get_exchange_prefix("UR2609") == "CZCE"
        assert TradingRules.get_exchange_prefix("lc2605") == "GFEX"

    def test_format_tqsdk_symbol(self):
        assert TradingRules.format_tqsdk_symbol("rb2605") == "SHFE.rb2605"
        assert TradingRules.format_tqsdk_symbol("FG2609") == "CZCE.FG609"
        assert TradingRules.format_tqsdk_symbol("ur2609") == "CZCE.UR609"
        # 测试3位年份格式（TQSDK返回格式）
        assert TradingRules.format_tqsdk_symbol("UR609") == "CZCE.UR609"
        assert TradingRules.format_tqsdk_symbol("ur609") == "CZCE.UR609"
        # 测试TQSDK完整格式
        assert TradingRules.format_tqsdk_symbol("CZCE.UR609") == "CZCE.UR609"
        assert TradingRules.format_tqsdk_symbol("SHFE.rb2605") == "SHFE.rb2605"

    def test_get_multiplier(self):
        """测试获取乘数"""
        # 测试已知品种的乘数
        assert TradingRules.get_multiplier("rb2605") == 10.0  # 螺纹钢
        assert TradingRules.get_multiplier("ag2608") == 15.0  # 白银
        assert TradingRules.get_multiplier("cu2608") == 5.0   # 铜
        
        # 测试未知品种的乘数
        assert TradingRules.get_multiplier("unknown") == 10  # 默认乘数
    
    def test_calculate_fee(self):
        """测试计算手续费"""
        # 测试白银的手续费计算
        fee = TradingRules.calculate_fee("ag2608", 8, 8379, is_open=True)
        # 手续费应该大于0
        assert fee > 0
        
        # 测试螺纹钢的手续费计算
        fee = TradingRules.calculate_fee("rb2605", 1, 3500, is_open=True)
        assert fee > 0
        
        # 测试铜的手续费计算
        fee = TradingRules.calculate_fee("cu2608", 1, 60000, is_open=True)
        assert fee > 0
    
    def test_is_market_closed(self):
        """测试判断市场是否收盘"""
        # 测试市场是否收盘（返回值应该是布尔值）
        result = TradingRules.is_market_closed()
        assert isinstance(result, bool)
    
    def test_calculate_margin(self):
        """测试计算保证金"""
        # 测试白银的保证金计算
        margin = TradingRules.calculate_margin("ag2608", 1, 8379)
        assert margin > 0
        
        # 测试螺纹钢的保证金计算
        margin = TradingRules.calculate_margin("rb2605", 1, 3500)
        assert margin > 0
        
        # 测试铜的保证金计算
        margin = TradingRules.calculate_margin("cu2608", 1, 60000)
        assert margin > 0

        margin = TradingRules.calculate_margin("CZCE.UR609", 1, 2000)
        assert margin == 2000 * 1 * 20 * 0.12
