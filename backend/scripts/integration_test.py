"""
集成测试脚本 - 验证多进程部署时的数据一致性
"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.cache import cache
from app.db import SessionLocal
from app.models.position import Position
from app.models.user import User
from app.services.price_service_v2 import get_price_service_v2


class IntegrationTest:
    def __init__(self):
        self.errors = []
        self.passed = 0
        
    def log(self, message: str, success: bool = True):
        symbol = "[OK]" if success else "[FAIL]"
        print(f"{symbol} {message}")
        if success:
            self.passed += 1
        else:
            self.errors.append(message)
    
    def test_redis_connection(self):
        """测试 Redis 连接"""
        try:
            cache.init()
            cache.set("test_key", "test_value", expire=60)
            result = cache.get("test_key")
            cache.delete("test_key")
            if result == "test_value":
                self.log("Redis 连接测试通过")
            else:
                self.log("Redis 读写测试失败", False)
        except Exception as e:
            self.log(f"Redis 连接失败: {e}", False)
    
    def test_redis_hash_operations(self):
        """测试 Redis Hash 操作"""
        try:
            test_data = {"field1": "value1", "field2": "value2"}
            cache.hsetall("test_hash", test_data, expire=60)
            result = cache.hgetall("test_hash")
            cache.delete("test_hash")
            if result == test_data:
                self.log("Redis Hash 操作测试通过")
            else:
                self.log("Redis Hash 操作失败", False)
        except Exception as e:
            self.log(f"Redis Hash 操作失败: {e}", False)
    
    def test_database_connection(self):
        """测试数据库连接"""
        try:
            from sqlalchemy import text
            db = SessionLocal()
            db.execute(text("SELECT 1"))
            db.close()
            self.log("数据库连接测试通过")
        except Exception as e:
            self.log(f"数据库连接失败: {e}", False)
    
    def test_price_service_singleton(self):
        """测试价格服务单例"""
        try:
            ps1 = get_price_service_v2()
            ps2 = get_price_service_v2()
            if ps1 is ps2:
                self.log("价格服务单例测试通过")
            else:
                self.log("价格服务单例测试失败", False)
        except Exception as e:
            self.log(f"价格服务测试失败: {e}", False)
    
    def test_price_service_properties(self):
        """测试价格服务属性"""
        try:
            ps = get_price_service_v2()
            assert hasattr(ps, 'is_running'), "缺少 is_running 属性"
            assert hasattr(ps, 'subscribed_symbols'), "缺少 subscribed_symbols 属性"
            assert hasattr(ps, 'price_cache'), "缺少 price_cache 属性"
            assert hasattr(ps, 'add_subscription'), "缺少 add_subscription 方法"
            assert hasattr(ps, 'remove_subscription'), "缺少 remove_subscription 方法"
            self.log("价格服务属性测试通过")
        except AssertionError as e:
            self.log(f"价格服务属性测试失败: {e}", False)
        except Exception as e:
            self.log(f"价格服务属性测试失败: {e}", False)
    
    def test_cache_fallback(self):
        """测试缓存降级机制"""
        try:
            original_redis = cache.redis
            cache.redis = None
            
            cache._memory_cache = {}
            cache._memory_cache_expiry = {}
            
            cache.set("fallback_test", {"data": "test"}, expire=60)
            result = cache.get("fallback_test")
            
            cache.redis = original_redis
            
            if result == {"data": "test"}:
                self.log("缓存降级机制测试通过")
            else:
                self.log("缓存降级机制测试失败", False)
        except Exception as e:
            self.log(f"缓存降级机制测试失败: {e}", False)
    
    def test_concurrent_cache_access(self):
        """测试并发缓存访问"""
        try:
            import threading
            import time
            
            errors = []
            
            def write_cache(thread_id):
                try:
                    for i in range(10):
                        cache.set(f"concurrent_{thread_id}_{i}", i, expire=60)
                except Exception as e:
                    errors.append(str(e))
            
            threads = []
            for i in range(5):
                t = threading.Thread(target=write_cache, args=(i,))
                threads.append(t)
                t.start()
            
            for t in threads:
                t.join()
            
            if not errors:
                self.log("并发缓存访问测试通过")
            else:
                self.log(f"并发缓存访问测试失败: {errors}", False)
        except Exception as e:
            self.log(f"并发缓存访问测试失败: {e}", False)
    
    def run_all_tests(self):
        """运行所有测试"""
        print("=" * 60)
        print("集成测试开始")
        print("=" * 60)
        
        self.test_redis_connection()
        self.test_redis_hash_operations()
        self.test_database_connection()
        self.test_price_service_singleton()
        self.test_price_service_properties()
        self.test_cache_fallback()
        self.test_concurrent_cache_access()
        
        print("\n" + "=" * 60)
        print(f"测试结果: {self.passed} 通过, {len(self.errors)} 失败")
        print("=" * 60)
        
        if self.errors:
            print("\n失败的测试:")
            for err in self.errors:
                print(f"  - {err}")
            return False
        return True


if __name__ == "__main__":
    tester = IntegrationTest()
    success = tester.run_all_tests()
    sys.exit(0 if success else 1)
