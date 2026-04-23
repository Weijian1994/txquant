import json
from typing import Optional, Any
import redis
from redis.connection import ConnectionPool
from app.config import settings
import time
import logging
import threading

logger = logging.getLogger(__name__)

_alert_sent = False

# 进程级别的全局内存缓存
_global_memory_cache = {}
_global_memory_cache_expiry = {}
_global_memory_cache_access = {}
_global_memory_cache_lock = threading.Lock()

# 文件缓存路径
import os
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_FILE_CACHE_PATH = str((_BACKEND_DIR / "file_cache").resolve())
os.makedirs(_FILE_CACHE_PATH, exist_ok=True)


class RedisCache:
    """Redis缓存管理类，支持Redis和内存缓存双模式
    
    特性：
    1. 使用连接池管理Redis连接，提高性能
    2. 支持从环境变量读取配置
    3. 自动降级到内存缓存
    4. 支持Pub/Sub消息队列
    """
    
    def __init__(self):
        self.redis: Optional[redis.Redis] = None
        self.pool: Optional[ConnectionPool] = None
        # 内存缓存作为降级方案（使用进程级别的全局内存缓存）
        global _global_memory_cache, _global_memory_cache_expiry, _global_memory_cache_access
        self._memory_cache = _global_memory_cache
        self._memory_cache_expiry = _global_memory_cache_expiry
        self._memory_cache_access = _global_memory_cache_access
        self._max_memory_cache_size = settings.max_memory_cache_size  # 最大缓存条目数
        self._initialized = False
        self._last_retry_time = 0
        self._retry_interval = settings.cache_retry_interval  # 失败后重试间隔
        self._lock = _global_memory_cache_lock
        
        # 确保文件缓存目录存在
        global _FILE_CACHE_PATH
        import os
        os.makedirs(_FILE_CACHE_PATH, exist_ok=True)
    
    def init(self):
        """初始化Redis连接池，失败时使用内存缓存"""
        global _alert_sent
        
        # 如果已经初始化成功，直接返回
        if self._initialized and self.redis:
            return
            
        # 如果最近刚重试过且失败，暂不重试，避免性能开销
        current_time = time.time()
        if self._initialized and not self.redis and (current_time - self._last_retry_time < self._retry_interval):
            return

        with self._lock:
            # 双重检查
            if self._initialized and self.redis:
                return
            if self._initialized and not self.redis and (current_time - self._last_retry_time < self._retry_interval):
                return
                
            self._last_retry_time = current_time
            try:
                self.pool = ConnectionPool(
                    host=settings.redis_host,
                    port=settings.redis_port,
                    db=settings.redis_db,
                    password=settings.redis_password or None,
                    max_connections=settings.redis_max_connections,
                    decode_responses=True,
                    socket_connect_timeout=settings.redis_connect_timeout,
                    socket_timeout=settings.redis_socket_timeout,
                    health_check_interval=30
                )
                
                self.redis = redis.Redis(connection_pool=self.pool)
                self.redis.ping()
                self._initialized = True
                logger.info("Redis connection pool initialized successfully")
                
                if _alert_sent:
                    try:
                        from app.core.alert import notifier
                        notifier.alert_redis_recovered()
                    except Exception:
                        pass
                    _alert_sent = False
            except Exception as e:
                logger.error(f"Redis connection failed: {e}")
                logger.info("Using memory cache as fallback")
                self.redis = None
                self.pool = None
                # 标记为已初始化，这样下次调用 init 方法时不会再次尝试连接 Redis
                self._initialized = True
                
                if not _alert_sent:
                    try:
                        from app.core.alert import notifier
                        notifier.alert_redis_down()
                    except Exception:
                        pass
                    _alert_sent = True
    
    def close(self):
        """关闭Redis连接池"""
        if self.pool:
            self.pool.disconnect()
            logger.info("Redis连接池已关闭")
        self._initialized = False
    
    def _clean_expired_memory_cache(self):
        """清理过期的内存缓存"""
        current_time = time.time()
        keys_to_delete = [
            key for key, expire_time in list(self._memory_cache_expiry.items())
            if expire_time < current_time
        ]
        
        if keys_to_delete:
            with self._lock:
                for key in keys_to_delete:
                    if key in self._memory_cache:
                        del self._memory_cache[key]
                    if key in self._memory_cache_expiry:
                        del self._memory_cache_expiry[key]
                    if key in self._memory_cache_access:
                        del self._memory_cache_access[key]
                logger.debug(f"清理了 {len(keys_to_delete)} 个过期缓存")
    
    def _evict_lru_if_needed(self):
        """LRU 淘汰：当缓存接近最大条目数时，淘汰最久未使用的条目"""
        # 当缓存达到最大容量的80%时开始淘汰，避免内存使用过高
        eviction_threshold = int(self._max_memory_cache_size * 0.8)
        if len(self._memory_cache) >= eviction_threshold:
            self._clean_expired_memory_cache()
            
            if len(self._memory_cache) >= eviction_threshold:
                # 获取所有缓存键的访问时间
                key_access = {}
                for key in list(self._memory_cache.keys()):
                    key_access[key] = self._memory_cache_access.get(key, 0)
                
                # 按访问时间排序
                sorted_keys = sorted(key_access.keys(), key=lambda k: key_access[k])
                
                # 淘汰到最大容量的60%，为新数据留出空间
                target_size = int(self._max_memory_cache_size * 0.6)
                evict_count = len(self._memory_cache) - target_size
                if evict_count > 0:
                    evicted = 0
                    for key in sorted_keys:
                        if evicted >= evict_count:
                            break
                        if key in self._memory_cache:
                            del self._memory_cache[key]
                            self._memory_cache_expiry.pop(key, None)
                            self._memory_cache_access.pop(key, None)
                            evicted += 1
                    logger.debug(f"LRU 淘汰 {evicted} 条缓存，当前缓存大小: {len(self._memory_cache)}")
    
    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        if not self._initialized:
            self.init()
            
        # 先尝试Redis
        if self.redis:
            try:
                value = self.redis.get(key)
                if value:
                    try:
                        return json.loads(value)
                    except (json.JSONDecodeError, TypeError):
                        # 如果不是 JSON 字符串，直接返回原始值
                        return value
            except Exception as e:
                logger.debug(f"获取Redis缓存失败: {e}")
        
        # 降级到内存缓存
        self._clean_expired_memory_cache()
        if key in self._memory_cache:
            self._memory_cache_access[key] = time.time()
            return self._memory_cache.get(key)
        
        # 尝试从文件缓存中获取数据
        try:
            import hashlib
            # 生成文件名，避免文件名中包含特殊字符
            file_name = hashlib.md5(key.encode()).hexdigest() + ".json"
            file_path = os.path.join(_FILE_CACHE_PATH, file_name)
            # 检查文件是否存在
            if os.path.exists(file_path):
                # 读取文件缓存
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                # 检查是否过期
                if data.get("expire", 0) > time.time():
                    # 将文件缓存中的数据添加到内存缓存中
                    with self._lock:
                        self._memory_cache[key] = data["value"]
                        self._memory_cache_expiry[key] = data["expire"]
                        self._memory_cache_access[key] = time.time()
                    logger.debug(f"从文件缓存获取: {key}")
                    return data["value"]
                else:
                    # 文件缓存已过期，删除文件
                    os.remove(file_path)
                    logger.debug(f"文件缓存已过期，删除: {key}")
        except Exception as e:
            logger.debug(f"从文件缓存获取失败: {e}")
        
        return None
    
    def set(self, key: str, value: Any, expire: int = 3600) -> bool:
        """设置缓存值"""
        if not self._initialized:
            self.init()
            
        # 先尝试Redis
        redis_success = False
        if self.redis:
            try:
                self.redis.setex(key, expire, json.dumps(value))
                redis_success = True
            except Exception as e:
                logger.debug(f"设置Redis缓存失败: {e}")
        
        # 无论Redis是否成功，都写入内存缓存和文件缓存，确保数据不丢失
        # 降级到内存缓存
        self._evict_lru_if_needed()
        with self._lock:
            self._memory_cache[key] = value
            self._memory_cache_expiry[key] = time.time() + expire
            self._memory_cache_access[key] = time.time()
        logger.debug(f"设置内存缓存: {key}")
        
        # 同时写入文件缓存，实现进程间共享
        try:
            import hashlib
            # 生成文件名，避免文件名中包含特殊字符
            file_name = hashlib.md5(key.encode()).hexdigest() + ".json"
            file_path = os.path.join(_FILE_CACHE_PATH, file_name)
            # 写入文件缓存
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "value": value,
                    "expire": time.time() + expire
                }, f)
            logger.debug(f"设置文件缓存: {key}")
        except Exception as e:
            logger.debug(f"设置文件缓存失败: {e}")
        
        return redis_success
    
    def delete(self, key: str) -> bool:
        """删除缓存值"""
        deleted = False
        # 先尝试Redis
        if self.redis:
            try:
                self.redis.delete(key)
                deleted = True
            except Exception as e:
                logger.debug(f"删除Redis缓存失败: {e}")
        
        # 同时删除内存缓存
        if key in self._memory_cache:
            del self._memory_cache[key]
            self._memory_cache_expiry.pop(key, None)
            self._memory_cache_access.pop(key, None)
            deleted = True
        
        # 同时删除文件缓存
        try:
            import hashlib
            # 生成文件名，避免文件名中包含特殊字符
            file_name = hashlib.md5(key.encode()).hexdigest() + ".json"
            file_path = os.path.join(_FILE_CACHE_PATH, file_name)
            # 检查文件是否存在
            if os.path.exists(file_path):
                # 删除文件缓存
                os.remove(file_path)
                logger.debug(f"删除文件缓存: {key}")
                deleted = True
        except Exception as e:
            logger.debug(f"删除文件缓存失败: {e}")
        
        return deleted
    
    def clear_pattern(self, pattern: str) -> bool:
        """清除匹配模式的所有缓存
        
        Args:
            pattern: 缓存键的模式，支持通配符*和?
        
        Returns:
            是否成功清除缓存
        
        安全措施：
        1. 验证pattern不能为空
        2. 限制单次删除的最大键数量，防止误删大量缓存
        3. 限制pattern中通配符的数量，防止过度匹配
        """
        # 验证pattern不能为空
        if not pattern or not pattern.strip():
            logger.warning("Attempted to clear cache with empty pattern")
            return False
        
        # 限制通配符数量，最多允许3个通配符（防止过度匹配）
        import re
        wildcard_count = len(re.findall(r'[*?]', pattern))
        if wildcard_count > 3:
            logger.warning(f"Pattern {pattern} has too many wildcards ({wildcard_count}), refused to execute")
            return False
        
        # 限制删除数量
        MAX_DELETE_COUNT = 1000
        
        if not self._initialized:
            self.init()
            
        cleared = False
        # 先尝试Redis
        if self.redis:
            try:
                keys = self.redis.keys(pattern)
                if keys:
                    # 限制删除数量
                    if len(keys) > MAX_DELETE_COUNT:
                        logger.warning(f"Pattern {pattern} matches {len(keys)} keys, limiting to {MAX_DELETE_COUNT}")
                        keys = keys[:MAX_DELETE_COUNT]
                    self.redis.delete(*keys)
                cleared = True
            except Exception as e:
                logger.debug(f"清除Redis缓存失败: {e}")
        
        # 同时清除内存缓存
        self._clean_expired_memory_cache()
        import fnmatch
        keys_to_delete = [
            key for key in self._memory_cache.keys()
            if fnmatch.fnmatch(key, pattern)
        ]
        # 限制删除数量
        if len(keys_to_delete) > MAX_DELETE_COUNT:
            logger.warning(f"Pattern {pattern} matches {len(keys_to_delete)} memory keys, limiting to {MAX_DELETE_COUNT}")
            keys_to_delete = keys_to_delete[:MAX_DELETE_COUNT]
        
        for key in keys_to_delete:
            del self._memory_cache[key]
            if key in self._memory_cache_expiry:
                del self._memory_cache_expiry[key]
            if key in self._memory_cache_access:
                del self._memory_cache_access[key]
        
        return cleared or len(keys_to_delete) > 0
    
    def publish(self, channel: str, message: Any) -> bool:
        """发布消息到频道（Pub/Sub）"""
        if not self._initialized:
            self.init()
            
        if self.redis:
            try:
                self.redis.publish(channel, json.dumps(message))
                return True
            except Exception as e:
                logger.debug(f"发布消息失败: {e}")
        return False
    
    def subscribe(self, *channels: str):
        """订阅频道（Pub/Sub）"""
        if not self._initialized:
            self.init()
            
        if self.redis:
            try:
                pubsub = self.redis.pubsub()
                pubsub.subscribe(*channels)
                return pubsub
            except Exception as e:
                logger.debug(f"订阅频道失败: {e}")
        return None
    
    def hget(self, name: str, key: str) -> Optional[Any]:
        """获取Hash字段值"""
        if not self._initialized:
            self.init()
            
        if self.redis:
            try:
                value = self.redis.hget(name, key)
                if value:
                    try:
                        return json.loads(value)
                    except (json.JSONDecodeError, TypeError):
                        return value
            except Exception as e:
                logger.debug(f"获取Redis Hash字段失败: {e}")
        
        # 降级到内存缓存
        self._clean_expired_memory_cache()
        if name in self._memory_cache and isinstance(self._memory_cache[name], dict):
            return self._memory_cache[name].get(key)
        return None
    
    def hset(self, name: str, key: str, value: Any, expire: int = 3600) -> bool:
        """设置Hash字段值"""
        if not self._initialized:
            self.init()
            
        # 先尝试Redis
        if self.redis:
            try:
                self.redis.hset(name, key, json.dumps(value))
                self.redis.expire(name, expire)
                return True
            except Exception as e:
                logger.debug(f"设置Redis Hash字段失败: {e}")
        
        # 降级到内存缓存
        self._evict_lru_if_needed()
        if name not in self._memory_cache or not isinstance(self._memory_cache[name], dict):
            self._memory_cache[name] = {}
        
        self._memory_cache[name][key] = value
        self._memory_cache_expiry[name] = time.time() + expire
        self._memory_cache_access[name] = time.time()
        return True
    
    def hgetall(self, name: str) -> dict:
        """获取哈希表所有内容"""
        if not self._initialized:
            self.init()
            
        if self.redis:
            try:
                data = self.redis.hgetall(name)
                result = {}
                for k, v in data.items():
                    try:
                        result[k] = json.loads(v)
                    except (json.JSONDecodeError, TypeError):
                        result[k] = v
                return result
            except Exception as e:
                logger.debug(f"获取Redis Hash所有字段失败: {e}")
        
        # 降级到内存缓存
        self._clean_expired_memory_cache()
        if name in self._memory_cache and isinstance(self._memory_cache[name], dict):
            self._memory_cache_access[name] = time.time()
            return self._memory_cache[name].copy()
        return {}
    
    def hsetall(self, name: str, mapping: dict, expire: int = 3600) -> bool:
        """批量设置Hash字段值"""
        if not self._initialized:
            self.init()
            
        # 先尝试Redis
        if self.redis:
            try:
                # 先删除旧的Hash表，避免数据残留
                self.redis.delete(name)
                # 对于所有Redis版本，使用hset逐个设置字段
                for k, v in mapping.items():
                    if isinstance(v, dict):
                        self.redis.hset(name, k, json.dumps(v))
                    else:
                        self.redis.hset(name, k, v)
                self.redis.expire(name, expire)
                logger.debug(f"成功设置Redis Hash字段: {name}, 字段数: {len(mapping)}")
                return True
            except Exception as e:
                logger.debug(f"批量设置Redis Hash字段失败: {e}")
        
        # 降级到内存缓存
        self._evict_lru_if_needed()
        if name not in self._memory_cache or not isinstance(self._memory_cache[name], dict):
            self._memory_cache[name] = {}
        else:
            # 清空旧的内存缓存，避免数据残留
            self._memory_cache[name].clear()
        
        self._memory_cache[name].update(mapping)
        self._memory_cache_expiry[name] = time.time() + expire
        self._memory_cache_access[name] = time.time()
        logger.debug(f"成功设置内存缓存 Hash字段: {name}, 字段数: {len(mapping)}")
        return True
    
    def expire(self, name: str, seconds: int) -> bool:
        """设置键的过期时间"""
        if self.redis:
            try:
                self.redis.expire(name, seconds)
                return True
            except Exception as e:
                logger.debug(f"设置过期时间失败: {e}")
        return False


# 单例模式
_cache_instance = None

def get_cache():
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = RedisCache()
        # 注意：这里不再自动调用 init()，由各进程启动时显式初始化或在首次读写时触发
    return _cache_instance

cache = get_cache()
