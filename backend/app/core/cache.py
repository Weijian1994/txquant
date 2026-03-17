import json
from typing import Optional, Any
import redis
from app.config import settings


class RedisCache:
    """Redis缓存管理类"""
    
    def __init__(self):
        self.redis: Optional[redis.Redis] = None
    
    def init(self):
        """初始化Redis连接"""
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
            self.redis = None
    
    def close(self):
        """关闭Redis连接"""
        if self.redis:
            self.redis.close()
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        if not self.redis:
            return None
        try:
            value = self.redis.get(key)
            if value:
                return json.loads(value)
        except Exception as e:
            print(f"获取缓存失败: {e}")
        return None
    
    def set(self, key: str, value: Any, expire: int = 3600) -> bool:
        """设置缓存值"""
        if not self.redis:
            return False
        try:
            self.redis.setex(key, expire, json.dumps(value))
            return True
        except Exception as e:
            print(f"设置缓存失败: {e}")
        return False
    
    def delete(self, key: str) -> bool:
        """删除缓存值"""
        if not self.redis:
            return False
        try:
            self.redis.delete(key)
            return True
        except Exception as e:
            print(f"删除缓存失败: {e}")
        return False
    
    def clear_pattern(self, pattern: str) -> bool:
        """清除匹配模式的所有缓存"""
        if not self.redis:
            return False
        try:
            keys = self.redis.keys(pattern)
            if keys:
                self.redis.delete(*keys)
            return True
        except Exception as e:
            print(f"清除缓存失败: {e}")
        return False


# 创建全局缓存实例
cache = RedisCache()
