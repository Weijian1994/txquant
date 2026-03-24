import re
import logging
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User
from app.models.strategy import Strategy, StrategyStatus
from app.schemas.common import ApiResponse
from app.schemas.strategy import StrategyConfig, StrategiesPutRequest, StrategiesStartRequest
from app.core.deps import get_current_user_id, get_current_user
from app.core.security import verify_password
from app.core.operation_log import get_client_ip, log_operation
from app.core.cache import cache

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/strategies", tags=["strategies"])

# 期货合约：2 字母 + 4 数字，如 rb2605
FUTURE_CODE_RE = re.compile(r"^[a-zA-Z]{2}\d{4}$")
# 股票：6 位数字 + .SH/.SZ
STOCK_CODE_RE = re.compile(r"^\d{6}\.(?:SH|SZ)$")


def _require_password(user: User, password: str) -> bool:
    """验证用户密码
    
    Args:
        user: 用户对象
        password: 密码字符串
    
    Returns:
        bool: 密码是否正确
    """
    return verify_password(password, user.password_hash)


def _validate_symbol_code(code: str, market: str) -> bool:
    """验证品种代码格式
    
    Args:
        code: 品种代码
        market: 市场类型 (future 或 stock)
    
    Returns:
        bool: 代码格式是否正确
    """
    if market == "future":
        return bool(FUTURE_CODE_RE.match(code.strip()))
    if market == "stock":
        return bool(STOCK_CODE_RE.match(code.strip()))
    return False


@router.get("", response_model=ApiResponse)
async def get_strategies(
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """获取策略配置"""
    # 尝试从缓存获取
    cache_key = f"strategy:config:{user_id}"
    try:
        cached_data = cache.get(cache_key)
        if cached_data and isinstance(cached_data, dict):
            return ApiResponse(code=0, msg="success", data=cached_data)
    except Exception:
        pass
    
    try:
        row = db.query(Strategy).filter(Strategy.user_id == user_id).first()
        if not row:
            data = {
                "symbols": [], 
                "risk": {"max_position_stock": 10, "max_position_future": 10, "daily_loss_limit": 5000}, 
                "status": "paused"
            }
            cache.set(cache_key, data, expire=3600)
            return ApiResponse(code=0, msg="success", data=data)
        
        # 安全地获取配置数据
        config = row.config
        if not isinstance(config, dict):
            config = {}
            
        data = {
            "symbols": config.get("symbols") if isinstance(config.get("symbols"), list) else [],
            "risk": config.get("risk") if isinstance(config.get("risk"), dict) else {"max_position_stock": 10, "max_position_future": 10, "daily_loss_limit": 5000},
            "status": row.status.value if row.status else "paused"
        }
        
        # 补全缺失字段
        if not data["risk"]:
            data["risk"] = {"max_position_stock": 10, "max_position_future": 10, "daily_loss_limit": 5000}
        
        for s in data["symbols"]:
            if isinstance(s, dict) and "mode" not in s:
                s["mode"] = "sim"
        
        # 写入缓存
        cache.set(cache_key, data, expire=3600)
        return ApiResponse(code=0, msg="success", data=data)
    except Exception as e:
        logger.error(f"获取策略配置失败: {e}")
        return ApiResponse(code=500, msg="获取策略配置失败", data=None)


@router.put("", response_model=ApiResponse)
async def put_strategies(
    body: StrategiesPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """更新策略配置
    
    Args:
        body: 包含策略配置的请求体
        request: HTTP请求对象
        db: 数据库会话
        user: 当前登录用户
    
    Returns:
        ApiResponse: 操作结果响应
    """
    if not _require_password(user, body.password):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    for s in body.config.symbols:
        if not _validate_symbol_code(s.code, s.market):
            return ApiResponse(code=1001, msg=f"品种代码格式错误: {s.code}（期货如 rb2605，股票如 600519.SH）", data=None)
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    config = body.config.model_dump()
    if not row:
        row = Strategy(user_id=user.id, config=config)
        db.add(row)
    else:
        row.config = config
    db.commit()
    db.refresh(row)
    
    # 清除缓存
    cache.delete(f"strategy:config:{user.id}")
    
    log_operation(db, user.id, "save_strategy", {"symbols_count": len(body.config.symbols)}, get_client_ip(request))
    return ApiResponse(code=0, msg="success", data=row.config)


@router.post("/start-all", response_model=ApiResponse)
async def start_all(
    body: StrategiesStartRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """启动所有策略
    
    Args:
        body: 包含密码的请求体
        request: HTTP请求对象
        db: 数据库会话
        user: 当前登录用户
    
    Returns:
        ApiResponse: 操作结果响应
    """
    if not _require_password(user, body.password):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    if not row:
        row = Strategy(user_id=user.id, config={"symbols": [], "risk": {"max_position_stock": 10, "max_position_future": 10, "daily_loss_limit": 5000}}, status=StrategyStatus.running)
        db.add(row)
    else:
        row.status = StrategyStatus.running
    db.commit()
    
    # 清除缓存
    cache.delete(f"strategy:config:{user.id}")
    
    log_operation(db, user.id, "strategy_start", {}, get_client_ip(request))
    return ApiResponse(code=0, msg="success")


@router.post("/pause-all", response_model=ApiResponse)
async def pause_all(
    body: StrategiesStartRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """暂停所有策略
    
    Args:
        body: 包含密码的请求体
        request: HTTP请求对象
        db: 数据库会话
        user: 当前登录用户
    
    Returns:
        ApiResponse: 操作结果响应
    """
    if not _require_password(user, body.password):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    if row:
        row.status = StrategyStatus.paused
        db.commit()
    
    # 清除缓存
    cache.delete(f"strategy:config:{user.id}")
    
    log_operation(db, user.id, "strategy_pause", {}, get_client_ip(request))
    return ApiResponse(code=0, msg="success")
