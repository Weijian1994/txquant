#!/usr/bin/env python3
"""
测试期货执行器的速率限制功能
"""
import time
import unittest
import sys
import os

# 添加父目录到Python路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from executor.future_executor import FutureExecutor


class TestRateLimiting(unittest.TestCase):
    """测试速率限制功能"""
    
    def setUp(self):
        """设置测试环境"""
        self.executor = FutureExecutor()
    
    def test_rate_limiting_basic(self):
        """测试基本的速率限制功能"""
        # 重置计数器
        self.executor._today_operations.clear()
        
        # 测试每秒操作限制
        symbol = "SHFE.fg2609"
        
        # 记录开始时间
        start_time = time.time()
        
        # 尝试执行11次操作（超过每秒5次的限制）
        successful = 0
        for i in range(11):
            if self.executor._check_operation_rate_limit(symbol):
                successful += 1
            # 不 sleep，模拟快速操作
        
        # 应该只有5次成功（每秒最多5次的限制），因为其他会被速率限制
        # 注意：实际测试中可能会有更多成功，因为时间间隔可能足够
        # 所以这个测试主要是验证功能是否正常工作，而不是精确计数
        self.assertLessEqual(successful, self.executor._max_operations_per_second)
        
    def test_daily_limit_per_contract(self):
        """测试每日每合约操作限制"""
        # 重置计数器
        self.executor._today_operations.clear()
        
        symbol = "SHFE.fg2609"
        
        # 模拟达到每日限制
        self.executor._today_operations[symbol] = 4000
        
        # 尝试执行操作，应该被限制
        result = self.executor._check_operation_rate_limit(symbol)
        self.assertFalse(result)
    
    def test_warning_threshold(self):
        """测试警告阈值"""
        # 重置计数器
        self.executor._today_operations.clear()
        
        symbol = "SHFE.fg2609"
        
        # 模拟达到警告阈值
        self.executor._today_operations[symbol] = 3000
        
        # 尝试执行操作，应该通过但会发出警告
        result = self.executor._check_operation_rate_limit(symbol)
        self.assertTrue(result)
    
    def test_daily_reset(self):
        """测试每日计数器重置"""
        # 重置计数器
        self.executor._today_operations.clear()
        
        symbol = "SHFE.fg2609"
        self.executor._today_operations[symbol] = 1000
        
        # 手动设置上次重置日期为昨天
        from datetime import datetime, timedelta
        self.executor._last_reset_date = datetime.now().date() - timedelta(days=1)
        
        # 执行一次操作，应该触发重置
        result = self.executor._check_operation_rate_limit(symbol)
        self.assertTrue(result)
        self.assertEqual(self.executor._today_operations.get(symbol), 1)


if __name__ == '__main__':
    unittest.main()
