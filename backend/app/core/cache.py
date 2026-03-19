import json
from typing import Optional, Any
import redis
from app.config import settings
import time


class RedisCache:
    """Redis缓存管理类，支持Redis和内存缓存双模式"""
    
    def __init__(self):
        self.redis: Optional[redis.Redis] = None
        # 内存缓存作为降级方案
        self._memory_cache: dict = {}
        self._memory_cache_expiry: dict = {}
    
    def init(self):
        """初始化Redis连接，失败时使用内存缓存"""
        try:
            self.redis = redis.Redis(
                host="localhost",
                port=6379,
                db=0,
                decode_responses=True
            )
            self.redis.ping()
            print("✅ Redis连接成功")
        except Exception as e:
            print(f"❌ Redis连接失败: {e}")
            print("ℹ️ 使用内存缓存作为降级方案")
            self.redis = None
    
    def close(self):
        """关闭Redis连接"""
        if self.redis:
            self.redis.close()
    
    def _clean_expired_memory_cache(self):
        """清理过期的内存缓存"""
        current_time = time.time()
        keys_to_delete = [
            key for key, expire_time in self._memory_cache_expiry.items()
            if expire_time < current_time
        ]
        for key in keys_to_delete:
            del self._memory_cache[key]
            del self._memory_cache_expiry[key]
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        # 先尝试Redis
        if self.redis:
            try:
                value = self.redis.get(key)
                if value:
                    return json.loads(value)
            except Exception as e:
                print(f"获取Redis缓存失败: {e}")
        
        # 降级到内存缓存
        self._clean_expired_memory_cache()
        if key in self._memory_cache:
            return self._memory_cache.get(key)
        
        return None
    
    def set(self, key: str, value: Any, expire: int = 3600) -> bool:
        """设置缓存值"""
        # 先尝试Redis
        if self.redis:
            try:
                self.redis.setex(key, expire, json.dumps(value))
                return True
            except Exception as e:
                print(f"设置Redis缓存失败: {e}")
        
        # 降级到内存缓存
        self._clean_expired_memory_cache()
        self._memory_cache[key] = value
        self._memory_cache_expiry[key] = time.time() + expire
        return True
    
    def delete(self, key: str) -> bool:
        """删除缓存值"""
        deleted = False
        # 先尝试Redis
        if self.redis:
            try:
                self.redis.delete(key)
                deleted = True
            except Exception as e:
                print(f"删除Redis缓存失败: {e}")
        
        # 同时删除内存缓存
        if key in self._memory_cache:
            del self._memory_cache[key]
            if key in self._memory_cache_expiry:
                del self._memory_cache_expiry[key]
            deleted = True
        
        return deleted
    
    def clear_pattern(self, pattern: str) -> bool:
        """清除匹配模式的所有缓存"""
        cleared = False
        # 先尝试Redis
        if self.redis:
            try:
                keys = self.redis.keys(pattern)
                if keys:
                    self.redis.delete(*keys)
                cleared = True
            except Exception as e:
                print(f"清除Redis缓存失败: {e}")
        
        # 同时清除内存缓存
        self._clean_expired_memory_cache()
        import fnmatch
        keys_to_delete = [
            key for key in self._memory_cache.keys()
            if fnmatch.fnmatch(key, pattern)
        ]
        for key in keys_to_delete:
            del self._memory_cache[key]
            if key in self._memory_cache_expiry:
                del self._memory_cache_expiry[key]
            cleared = True
        
        return cleared


# 创建全局缓存实例
cache = RedisCache()
