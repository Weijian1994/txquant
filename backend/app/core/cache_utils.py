"""
缓存工具模块

统一缓存键命名规范，建立缓存依赖关系，确保数据一致性
"""
from typing import Optional, List, Dict
from app.core.cache import cache
import logging

logger = logging.getLogger(__name__)

# 缓存键前缀
CACHE_PREFIX = {
    "account": "data:{user_id}:account",
    "positions": "data:{user_id}:positions",
    "position_symbols": "data:position:symbols",
    "price": "data:price:{symbol}",
    "risk_degree": "data:{user_id}:risk:degree:{mode}",
    "dashboard": "data:{user_id}:dashboard",
    "service_status": "data:service:status:{service}",
    "service_heartbeat": "data:service:heartbeat:{service}",
    "has_positions": "data:service:has_positions"
}

# 缓存依赖关系
CACHE_DEPENDENCIES = {
    "account": ["positions", "price"],
    "dashboard": ["account", "positions", "price"],
    "positions": ["price"]
}

# 缓存过期时间（秒）
CACHE_EXPIRE = {
    "account": 5,  # 账户数据 5秒
    "positions": 60,  # 持仓数据 60秒
    "position_symbols": 60,  # 持仓品种 60秒
    "price": 30,  # 价格数据 30秒
    "risk_degree": 60,  # 风险度 60秒
    "dashboard": 2,  # 仪表盘数据 2秒
    "service_status": 30,  # 服务状态 30秒
    "service_heartbeat": 30,  # 服务心跳 30秒
    "has_positions": 5  # 是否有持仓 5秒
}

def get_cache_key(key_type: str, **kwargs) -> str:
    """
    获取缓存键
    
    Args:
        key_type: 缓存类型
        **kwargs: 替换参数
    
    Returns:
        格式化后的缓存键
    """
    if key_type not in CACHE_PREFIX:
        raise ValueError(f"Invalid cache key type: {key_type}")
    
    return CACHE_PREFIX[key_type].format(**kwargs)

def set_cache(key_type: str, value, **kwargs) -> bool:
    """
    设置缓存
    
    Args:
        key_type: 缓存类型
        value: 缓存值
        **kwargs: 替换参数
    
    Returns:
        是否设置成功
    """
    try:
        cache_key = get_cache_key(key_type, **kwargs)
        expire = CACHE_EXPIRE.get(key_type, 60)
        cache.set(cache_key, value, expire=expire)
        logger.debug(f"Cache set: {cache_key}")
        return True
    except Exception as e:
        logger.error(f"Cache set error: {e}")
        return False

def get_cache(key_type: str, **kwargs) -> Optional[any]:
    """
    获取缓存
    
    Args:
        key_type: 缓存类型
        **kwargs: 替换参数
    
    Returns:
        缓存值
    """
    try:
        cache_key = get_cache_key(key_type, **kwargs)
        value = cache.get(cache_key)
        logger.debug(f"Cache get: {cache_key}, value: {value}")
        return value
    except Exception as e:
        logger.error(f"Cache get error: {e}")
        return None

def delete_cache(key_type: str, **kwargs) -> bool:
    """
    删除缓存
    
    Args:
        key_type: 缓存类型
        **kwargs: 替换参数
    
    Returns:
        是否删除成功
    """
    try:
        cache_key = get_cache_key(key_type, **kwargs)
        cache.delete(cache_key)
        logger.debug(f"Cache deleted: {cache_key}")
        return True
    except KeyError as e:
        # 缺少必要参数，记录并返回失败
        logger.debug(f"Cache delete skipped: missing required parameter {e}")
        return False
    except Exception as e:
        logger.error(f"Cache delete error: {e}")
        return False

def delete_cache_with_dependencies(key_type: str, **kwargs) -> bool:
    """
    删除缓存及其依赖的缓存
    
    Args:
        key_type: 缓存类型
        **kwargs: 替换参数
    
    Returns:
        是否删除成功
    
    注意：
    - 当 key_type 为 'price' 时，不删除价格缓存本身（因为可能是刚设置的）
    - 但仍然会删除依赖于价格缓存的其他缓存
    """
    try:
        # 判断是否需要删除当前缓存
        # 当更新价格缓存时，不删除价格缓存本身，避免删除刚刚设置的价格缓存
        should_delete_current = key_type != "price"
        
        if should_delete_current:
            delete_cache(key_type, **kwargs)
        
        # 删除依赖于当前缓存的其他缓存
        for dependent_key, dependencies in CACHE_DEPENDENCIES.items():
            if key_type in dependencies:
                # 构建依赖缓存的键并删除
                try:
                    # 尝试构建缓存键，检查是否有足够的参数
                    # 尝试构建键，如果缺少参数会抛出KeyError
                    get_cache_key(dependent_key, **kwargs)
                    # 如果成功构建键，删除缓存
                    delete_cache(dependent_key, **kwargs)
                except KeyError:
                    # 缺少必要参数，跳过
                    logger.debug(f"Skip deleting dependent cache {dependent_key} without required parameters")
                except Exception as e:
                    # 其他错误，记录并继续
                    logger.debug(f"Error deleting dependent cache {dependent_key}: {e}")
        
        logger.debug(f"Cache and dependencies deleted: {key_type}")
        return True
    except Exception as e:
        logger.error(f"Cache delete with dependencies error: {e}")
        return False

def invalidate_cache_for_symbol(symbol: str) -> bool:
    """
    当品种价格变化时，使相关缓存失效
    
    Args:
        symbol: 品种代码
    
    Returns:
        是否操作成功
    """
    try:
        # 删除价格缓存
        delete_cache("price", symbol=symbol)
        
        # 使所有用户的账户和持仓缓存失效
        # 注意：这里简化处理，实际项目中可能需要更精细的管理
        # 可以通过Redis的keys命令查找相关缓存，但在生产环境中应谨慎使用
        
        logger.debug(f"Cache invalidated for symbol: {symbol}")
        return True
    except Exception as e:
        logger.error(f"Cache invalidate error: {e}")
        return False

def invalidate_cache_for_user(user_id: int) -> bool:
    """
    当用户数据变化时，使相关缓存失效
    
    Args:
        user_id: 用户ID
    
    Returns:
        是否操作成功
    """
    try:
        # 删除用户相关的所有缓存
        delete_cache("account", user_id=user_id)
        delete_cache("positions", user_id=user_id)
        delete_cache("dashboard", user_id=user_id)
        delete_cache("risk_degree", user_id=user_id, mode="sim")
        delete_cache("risk_degree", user_id=user_id, mode="real")
        
        logger.debug(f"Cache invalidated for user: {user_id}")
        return True
    except Exception as e:
        logger.error(f"Cache invalidate for user error: {e}")
        return False
