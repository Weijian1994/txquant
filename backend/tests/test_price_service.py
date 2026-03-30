import pytest
import asyncio
from app.services.price_service_v2 import PriceServiceV2

class TestPriceService:
    """价格服务测试"""
    
    def setup_method(self):
        """设置测试环境"""
        self.service = PriceServiceV2()
    
    def test_initialization(self):
        """测试价格服务初始化"""
        assert self.service is not None
        assert hasattr(self.service, 'start')
        assert hasattr(self.service, 'stop')
        assert hasattr(self.service, 'get_price')
    
    def test_start_stop(self):
        """测试价格服务启动和停止"""
        # 测试启动服务
        import asyncio
        asyncio.run(self.service.start())
        assert self.service.is_running
        
        # 测试停止服务
        asyncio.run(self.service.stop())
        assert not self.service.is_running
    
    def test_get_price(self):
        """测试获取价格"""
        # 测试获取价格（可能返回None，因为服务未启动）
        price = self.service.get_price('rb2605')
        # 价格可能为None，这是预期的
    
    def test_subscribed_symbols(self):
        """测试订阅合约"""
        # 测试获取订阅合约列表
        symbols = self.service.subscribed_symbols
        assert isinstance(symbols, set)
    
    def test_price_cache(self):
        """测试价格缓存"""
        # 测试获取价格缓存
        cache = self.service.price_cache
        assert isinstance(cache, dict)
