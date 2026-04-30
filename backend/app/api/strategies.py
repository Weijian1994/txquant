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

# 期货合约：1+ 字母 + 3-4 数字
FUTURE_CODE_RE = re.compile(r"^[a-zA-Z]+\d{3,4}$")
# 股票：6 位数字，可带 .SH/.SZ 后缀
STOCK_CODE_RE = re.compile(r"^\d{6}(?:\.(?:SH|SZ))?$")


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
        c = code.strip()
        if not FUTURE_CODE_RE.match(c):
            return False
        m = re.search(r"(\d{3,4})$", c)
        if not m:
            return False
        digits = m.group(1)
        try:
            month = int(digits[-2:])
        except Exception:
            return False
        if month < 1 or month > 12:
            return False
        if len(digits) == 3:
            try:
                from app.services.trading_rules import TradingRules
                if TradingRules.get_exchange_prefix(c) != "CZCE":
                    return False
            except Exception:
                return False
        return True
    if market == "stock":
        return bool(STOCK_CODE_RE.match(code.strip()))
    return False


@router.get("", response_model=ApiResponse)
async def get_strategies(
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    """获取策略配置"""
    # 优先从缓存获取
    cache_key = f"strategy:config:{user_id}"
    try:
        cached_data = cache.get(cache_key)
        if cached_data is not None and isinstance(cached_data, dict):
            logger.debug(f"Cache hit for strategy config: {user_id}")
            return ApiResponse(code=0, msg="success", data=cached_data)
        logger.debug(f"Cache miss for strategy config: {user_id}")
    except Exception as e:
        logger.error(f"Cache get error: {e}")
    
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
        logger.info(f"Row config type: {type(config)}, value: {config}")
        
        if isinstance(config, str):
            import json
            try:
                config = json.loads(config)
                logger.info(f"Parsed config JSON: {config}")
                logger.info(f"Parsed config keys: {list(config.keys())}")
            except Exception as e:
                logger.error(f"Failed to parse strategy config JSON string: {e}")
                config = {}
        elif not isinstance(config, dict):
            logger.info(f"Config is not a dict, setting to empty dict")
            config = {}
        else:
            logger.info(f"Config is already a dict, keys: {list(config.keys())}")
            
        # 深度提取 symbols，处理可能嵌套在 config 字段下的情况
        symbols = config.get("symbols")
        logger.info(f"Extracted symbols: {symbols}, type: {type(symbols)}")
        if not isinstance(symbols, list):
            # 尝试从嵌套的 config 键中提取
            inner_config = config.get("config")
            logger.info(f"Inner config: {inner_config}, type: {type(inner_config)}")
            if isinstance(inner_config, dict):
                symbols = inner_config.get("symbols")
                logger.info(f"Extracted symbols from inner config dict: {symbols}")
            elif isinstance(inner_config, str):
                import json
                try:
                    symbols = json.loads(inner_config).get("symbols")
                    logger.info(f"Extracted symbols from inner config string: {symbols}")
                except Exception as e:
                    logger.error(f"Failed to parse inner config JSON string: {e}")
                    pass
            logger.info(f"Final extracted symbols: {symbols}, type: {type(symbols)}")
        
        risk = config.get("risk")
        logger.info(f"Extracted risk: {risk}, type: {type(risk)}")
        if not isinstance(risk, dict):
            inner_config = config.get("config")
            if isinstance(inner_config, dict):
                risk = inner_config.get("risk")
            elif isinstance(inner_config, str):
                import json
                try:
                    risk = json.loads(inner_config).get("risk")
                except Exception as e:
                    logger.error(f"Failed to parse inner config JSON string: {e}")
                    pass
            logger.info(f"Extracted risk from inner config: {risk}")

        data = {
            "symbols": symbols if isinstance(symbols, list) else [],
            "risk": risk if isinstance(risk, dict) else {"max_position_stock": 10, "max_position_future": 10, "daily_loss_limit": 5000},
            "status": row.status.value if hasattr(row.status, "value") else str(row.status)
        }
        
        # 补全缺失字段
        if not data["risk"]:
            data["risk"] = {"max_position_stock": 10, "max_position_future": 10, "daily_loss_limit": 5000}
        
        for s in data["symbols"]:
            if isinstance(s, dict) and "mode" not in s:
                s["mode"] = "sim"
        
        # 写入缓存，提高响应速度
        cache.set(cache_key, data, expire=3600)
        logger.debug(f"Cache set for strategy config: {user_id}, symbols: {len(data['symbols'])}")
        return ApiResponse(code=0, msg="success", data=data)
    except Exception as e:
        logger.error(f"获取策略配置失败: {e}")
        import traceback
        logger.error(f"Stack trace: {traceback.format_exc()}")
        return ApiResponse(code=500, msg=f"获取策略配置失败: {str(e)}", data=None)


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
    
    # 验证并规范化参数
    for s in body.config.symbols:
        if not _validate_symbol_code(s.code, s.market):
            logger.error(f"Invalid symbol code: {s.code} for market: {s.market}")
            return ApiResponse(code=1001, msg=f"品种代码格式错误: {s.code}（期货如 rb2605，股票如 600519.SH）", data=None)
        
        # 处理股票代码后缀
        if s.market == "stock" and not s.code.strip().endswith(".SH") and not s.code.strip().endswith(".SZ"):
            # 6开头的股票默认为上海交易所
            if s.code.strip().startswith("6"):
                s.code = f"{s.code.strip()}.SH"
            else:
                # 其他开头的股票默认为深圳交易所
                s.code = f"{s.code.strip()}.SZ"
        
        # 限制流动性、趋势性、波动性参数最大值为 2.0
        if hasattr(s, 'liquidity') and s.liquidity is not None:
            s.liquidity = min(float(s.liquidity), 2.0)
        if hasattr(s, 'trend') and s.trend is not None:
            s.trend = min(float(s.trend), 2.0)
        if hasattr(s, 'volatility') and s.volatility is not None:
            s.volatility = min(float(s.volatility), 2.0)
            
    logger.debug(f"Updating strategy config for user {user.id}, symbols: {len(body.config.symbols)}")
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    config = body.config.model_dump()
    if not row:
        logger.debug(f"Creating new strategy config for user {user.id}")
        row = Strategy(user_id=user.id, config=config)
        db.add(row)
    else:
        logger.debug(f"Updating existing strategy config for user {user.id}")
        row.config = config
    db.commit()
    db.refresh(row)
    
    # 清除缓存
    cache.delete(f"strategy:config:{user.id}")
    logger.debug(f"Cache deleted for strategy config: {user.id}")
    
    log_operation(db, user.id, "save_strategy", {"symbols_count": len(body.config.symbols)}, get_client_ip(request))
    logger.info(f"Strategy config saved for user {user.id}, symbols: {len(body.config.symbols)}")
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
        logger.error(f"Password verification failed for user {user.id}")
        return ApiResponse(code=1003, msg="密码错误", data=None)
    
    logger.debug(f"Starting all strategies for user {user.id}")
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    if not row:
        logger.debug(f"Creating new strategy config for user {user.id} with running status")
        row = Strategy(user_id=user.id, config={"symbols": [], "risk": {"max_position_stock": 10, "max_position_future": 10, "daily_loss_limit": 5000}}, status=StrategyStatus.running)
        db.add(row)
    else:
        logger.debug(f"Updating strategy status to running for user {user.id}")
        row.status = StrategyStatus.running
    db.commit()
    
    # 清除缓存
    cache.delete(f"strategy:config:{user.id}")
    logger.debug(f"Cache deleted for strategy config: {user.id}")
    
    log_operation(db, user.id, "strategy_start", {}, get_client_ip(request))
    logger.info(f"All strategies started for user {user.id}")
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
        logger.error(f"Password verification failed for user {user.id}")
        return ApiResponse(code=1003, msg="密码错误", data=None)
    
    logger.debug(f"Pausing all strategies for user {user.id}")
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    if row:
        logger.debug(f"Updating strategy status to paused for user {user.id}")
        row.status = StrategyStatus.paused
        db.commit()
    else:
        logger.debug(f"No strategy config found for user {user.id}, skipping pause")
    
    # 清除缓存
    cache.delete(f"strategy:config:{user.id}")
    logger.debug(f"Cache deleted for strategy config: {user.id}")
    
    log_operation(db, user.id, "strategy_pause", {}, get_client_ip(request))
    logger.info(f"All strategies paused for user {user.id}")
    return ApiResponse(code=0, msg="success")
