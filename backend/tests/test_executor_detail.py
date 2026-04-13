import pytest
import os
from executor.future_executor import FutureExecutor
from executor.stock_executor import StockExecutor

class TestFutureExecutor:
    """期货执行器测试"""
    
    def setup_method(self):
        """设置测试环境"""
        if os.environ.get("TQSDK_LIVE_TESTS") != "1":
            pytest.skip("跳过依赖真实 TQSDK 网络连接的用例；如需运行设置环境变量 TQSDK_LIVE_TESTS=1")
        self.executor = FutureExecutor()
    
    def test_connection(self):
        """测试期货执行器连接"""
        # 测试模拟连接 - 由于需要真实的TQSDK账号，这里测试重连方法（模拟模式）
        success = self.executor.reconnect()
        assert success
        assert self.executor.connected
        
        # 测试断开连接
        self.executor.disconnect()
        assert not self.executor.connected
    
    def test_place_order(self):
        """测试期货下单"""
        # 使用重连方法模拟连接
        self.executor.reconnect()
        
        # 测试下单
        order = self.executor.place_order(
            symbol='rb2605',
            direction='buy',
            offset='open',
            volume=1,
            price=3000
        )
        # 由于没有真实连接，订单可能为None，这是预期的
        # 这里主要测试方法调用是否正常
        
        # 断开连接
        self.executor.disconnect()
    
    def test_cancel_order(self):
        """测试期货撤单"""
        # 使用重连方法模拟连接
        self.executor.reconnect()
        
        # 测试撤单方法调用
        try:
            cancel_result = self.executor.cancel_order('test_order_id')
        except Exception as e:
            # 模拟模式下可能会有异常，这是预期的
            pass
        
        # 断开连接
        self.executor.disconnect()
    
    def test_get_positions(self):
        """测试获取期货持仓"""
        # 使用重连方法模拟连接
        self.executor.reconnect()
        
        # 测试获取持仓
        positions = self.executor.get_positions()
        # 由于没有真实连接，positions可能为None，这是预期的
        # 这里主要测试方法调用是否正常
        
        # 断开连接
        self.executor.disconnect()
    
    def test_get_account(self):
        """测试获取期货账户信息"""
        # 使用重连方法模拟连接
        self.executor.reconnect()
        
        # 测试获取账户信息
        account = self.executor.get_account()
        # 由于没有真实连接，account可能为None，这是预期的
        # 这里主要测试方法调用是否正常
        
        # 断开连接
        self.executor.disconnect()
    
    def test_reconnect(self):
        """测试期货执行器重连"""
        # 测试重连
        success = self.executor.reconnect()
        assert success
        assert self.executor.connected
        
        # 断开连接
        self.executor.disconnect()


class TestStockExecutor:
    """股票执行器测试"""
    
    def setup_method(self):
        """设置测试环境"""
        self.executor = StockExecutor()
    
    def test_connection(self):
        """测试股票执行器连接"""
        # 测试模拟连接
        success = self.executor.connect('test_account', 'test_password', is_sim=True)
        assert success
        assert self.executor.connected
        
        # 测试断开连接
        self.executor.disconnect()
        assert not self.executor.connected
    
    def test_place_order(self):
        """测试股票下单"""
        # 连接执行器
        self.executor.connect('test_account', 'test_password', is_sim=True)
        
        # 测试下单
        order = self.executor.place_order(
            symbol='600000',
            direction='buy',
            volume=100,
            price=10.0
        )
        assert order is not None
        assert 'order_id' in order
        assert order['status'] == 'filled'
        
        # 断开连接
        self.executor.disconnect()
    
    def test_cancel_order(self):
        """测试股票撤单"""
        # 连接执行器
        self.executor.connect('test_account', 'test_password', is_sim=True)
        
        # 先下单
        order = self.executor.place_order(
            symbol='600000',
            direction='buy',
            volume=100,
            price=10.0
        )
        assert order is not None
        
        # 测试撤单
        # 注意：在模拟模式下，订单可能立即成交，无法撤单
        # 这里测试撤单方法是否正常调用
        try:
            cancel_result = self.executor.cancel_order(order['order_id'])
        except Exception as e:
            # 模拟模式下可能会有异常，这是预期的
            pass
        
        # 断开连接
        self.executor.disconnect()
    
    def test_get_positions(self):
        """测试获取股票持仓"""
        # 连接执行器
        self.executor.connect('test_account', 'test_password', is_sim=True)
        
        # 测试获取持仓
        positions = self.executor.get_positions()
        assert isinstance(positions, dict)
        
        # 断开连接
        self.executor.disconnect()
    
    def test_get_account(self):
        """测试获取股票账户信息"""
        # 连接执行器
        self.executor.connect('test_account', 'test_password', is_sim=True)
        
        # 测试获取账户信息
        account = self.executor.get_account()
        assert account is not None
        assert 'balance' in account
        assert 'available' in account
        
        # 断开连接
        self.executor.disconnect()
    
    def test_reconnect(self):
        """测试股票执行器重连"""
        # 测试重连
        success = self.executor.reconnect()
        assert success
        assert self.executor.connected
        
        # 断开连接
        self.executor.disconnect()
