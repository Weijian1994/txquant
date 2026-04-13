from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.db import get_db
from app.models.user import User
from app.models.account import FutureAccount, FutureMode, StockAccount, StockMode, Account
from app.schemas.common import ApiResponse
from app.schemas.account import FutureAccountPutRequest, FutureAccountTestRequest, StockAccountPutRequest, StockAccountTestRequest
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.core.encrypt import encrypt_account_password, decrypt_account_password
from app.core.operation_log import get_client_ip, log_operation
from app.core.cache import cache
import logging

logger = logging.getLogger(__name__)

# 延迟导入，避免启动时失败
EXECUTOR_AVAILABLE = False
get_executor = None
STOCK_EXECUTOR_AVAILABLE = False
get_stock_executor = None

# 尝试导入执行器
try:
    from executor.future_executor import get_executor
    EXECUTOR_AVAILABLE = True
except Exception as e:
    logger.warning(f"期货执行器导入失败: {e}")

try:
    from executor.stock_executor import get_stock_executor
    STOCK_EXECUTOR_AVAILABLE = True
except Exception as e:
    logger.warning(f"股票执行器导入失败: {e}")

router = APIRouter(prefix="/account", tags=["account"])


@router.get("/summary", response_model=ApiResponse)
async def get_account_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # 总是获取最新的风险度
    from app.core.cache_utils import get_cache, get_cache_key
    risk_degree_sim = get_cache("risk_degree", user_id=user.id, mode="sim") or 0.0
    risk_degree_real = get_cache("risk_degree", user_id=user.id, mode="real") or 0.0
    
    # 基础账户数据
    from app.config import settings
    static_balance = settings.default_initial_balance  # 默认初始资金
    today_realized_pnl = 0.0
    total_floating_pnl_asset = 0.0
    total_floating_pnl_today = 0.0
    
    # 从PriceServiceV2获取价格数据
    # 从Redis获取持仓数据
    positions_data = cache.hgetall(get_cache_key("positions", user_id=user.id))
    
    from app.services.trading_rules import TradingRules
    from datetime import datetime
    now = datetime.now()
    
    # 检查是否是交易时间
    is_trading_time = not TradingRules.is_market_closed()
    
    # 处理持仓数据
    if positions_data:
        def _valid_price(v):
            try:
                fv = float(v)
                if fv == fv and fv > 0:
                    return fv
            except Exception:
                pass
            return None

        for pos_id, pos_data in positions_data.items():
            if isinstance(pos_data, dict):
                symbol = pos_data.get("symbol", "")
                volume = pos_data.get("volume", 0)
                direction = pos_data.get("direction", "long")
                entry_price = pos_data.get("entry_price", 0)
                actual_entry_price = pos_data.get("actual_entry_price", 0)
                current_price = pos_data.get("current_price", entry_price)
                
                if volume and volume > 0:
                    price_data = get_cache("price", symbol=symbol)
                    if not price_data and symbol and "." in symbol:
                        price_data = get_cache("price", symbol=symbol.split(".")[-1])

                    latest_price = _valid_price(price_data.get("price") if isinstance(price_data, dict) else None) if price_data else None
                    open_price = _valid_price(price_data.get("open") if isinstance(price_data, dict) else None) if price_data else None

                    current_f = _valid_price(latest_price) or _valid_price(current_price)
                    entry_f = _valid_price(entry_price)
                    actual_entry_f = _valid_price(actual_entry_price)
                    cost_f = actual_entry_f or entry_f or (open_price if (open_price and is_trading_time) else None)

                    if not current_f or not cost_f:
                        if is_trading_time:
                            logger.warning(f"today_pnl skipped: symbol={symbol}, volume={volume}, current={current_f}, cost={cost_f}")
                        continue
                    
                    multiplier = TradingRules.get_multiplier(symbol)
                    pnl = 0.0
                    
                    if direction == "long" or direction == 1:
                        pnl = (current_f - cost_f) * volume * multiplier
                    else:
                        pnl = (cost_f - current_f) * volume * multiplier
                    
                    # 计算开仓手续费 (基于名义价值)
                    open_fee = TradingRules.calculate_fee(symbol, volume, cost_f, is_open=True)
                    
                    # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
                    floating_pnl_for_asset = pnl - open_fee
                    total_floating_pnl_asset += floating_pnl_for_asset
                    total_floating_pnl_today += floating_pnl_for_asset
    
    # 尝试从数据库获取已实现盈亏
    from app.models.account import Account
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account:
        static_balance = account.static_balance or static_balance
        today_realized_pnl = account.realized_pnl or 0.0
    
    data = {
        "total_asset": static_balance + total_floating_pnl_asset, 
        "static_balance": static_balance,
        "today_pnl": today_realized_pnl + total_floating_pnl_today,  # 今日盈亏 = 今日已实现盈亏 + 今日浮动盈亏
        "realized_pnl": today_realized_pnl,  # 今日已实现盈亏
        "floating_pnl": total_floating_pnl_today,  # 今日浮动盈亏
        "risk_degree_sim": risk_degree_sim,
        "risk_degree_real": risk_degree_real,
        "is_trading_time": is_trading_time
    }
    
    # 缓存实时计算结果
    from app.core.cache_utils import set_cache
    set_cache("account", data, user_id=user.id)
    
    return ApiResponse(
        code=0,
        msg="success",
        data=data,
    )


@router.get("/future", response_model=ApiResponse)
async def get_future_account(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Getting future account for user {user.id}")
    # 尝试从缓存获取
    cache_key = f"account:future:{user.id}"
    cached_data = cache.get(cache_key)
    if cached_data:
        logger.debug(f"Cache hit for future account: {user.id}")
        return ApiResponse(code=0, msg="success", data=cached_data)
    
    row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
    if not row:
        logger.debug(f"No future account found for user {user.id}, returning default")
        data = {"account_id": "", "future_company": None, "ctp_app_id": None, "ctp_auth_code": None, "mode": "sim"}
        # 缓存1小时
        cache.set(cache_key, data, expire=3600)
        return ApiResponse(code=0, msg="success", data=data)
    data = {
        "account_id": row.account_id,
        "future_company": row.future_company,
        "ctp_app_id": row.ctp_app_id,
        "ctp_auth_code": row.ctp_auth_code,
        "mode": row.mode.value,
    }
    # 缓存1小时
    cache.set(cache_key, data, expire=3600)
    logger.debug(f"Returning future account for user {user.id}")
    return ApiResponse(
        code=0,
        msg="success",
        data=data,
    )


@router.put("/future", response_model=ApiResponse)
async def put_future_account(
    body: FutureAccountPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Saving future account for user {user.id}")
    try:
        if not verify_password(body.login_pwd, user.password_hash):
            logger.warning(f"Password verification failed for user {user.id}")
            return ApiResponse(code=1003, msg="密码错误", data=None)
        
        encrypted = encrypt_account_password(body.password)
        row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
        if not row:
            logger.debug(f"Creating new future account for user {user.id}")
            row = FutureAccount(
                    user_id=user.id,
                    account_id=body.account_id,
                    password_encrypted=encrypted,
                    future_company=body.future_company,
                    ctp_app_id=body.ctp_app_id,
                    ctp_auth_code=body.ctp_auth_code,
                    mode=FutureMode(body.mode) if body.mode in ("sim", "real") else FutureMode.sim,
                )
            db.add(row)
        else:
            logger.debug(f"Updating existing future account for user {user.id}")
            row.account_id = body.account_id
            row.password_encrypted = encrypted
            row.future_company = body.future_company
            row.ctp_app_id = body.ctp_app_id
            row.ctp_auth_code = body.ctp_auth_code
            row.mode = FutureMode(body.mode) if body.mode in ("sim", "real") else FutureMode.sim
        db.commit()
        
        # 清除缓存
        cache.delete(f"account:future:{user.id}")
        logger.debug(f"Cache cleared for future account: {user.id}")
        
        log_operation(db, user.id, "save_future_account", {"account_id": body.account_id, "mode": body.mode}, get_client_ip(request))
        logger.debug(f"Future account saved successfully for user {user.id}")
        return ApiResponse(code=0, msg="success")
    except ValueError as e:
        logger.warning(f"Value error saving future account: {e}")
        return ApiResponse(code=1004, msg=str(e), data=None)
    except Exception as e:
        logger.error(f"保存期货账户失败: {e}")
        return ApiResponse(code=1005, msg="保存失败，请稍后重试", data=None)


@router.post("/future/test", response_model=ApiResponse)
def test_future_account(body: FutureAccountTestRequest):
    logger.debug(f"Testing future account connection: {body.account_id}")
    try:
        if not EXECUTOR_AVAILABLE or not get_executor:
            logger.warning("Executor not available for future account test")
            return ApiResponse(code=1005, msg="执行器不可用", data={"connected": False})
        
        # 记录CTP参数（供未来扩展使用）
        logger.debug(f"测试连接CTP参数 - App ID: {body.ctp_app_id}, Auth Code: {body.ctp_auth_code}, Future Company: {body.future_company}")
        
        executor = get_executor()
        try:
            logger.debug(f"Connecting to future account: {body.account_id}, mode: {body.mode}, company: {body.future_company}")
            connected = executor.connect(body.account_id, body.password, is_sim=(body.mode == "sim"), future_company=body.future_company)
            if connected:
                logger.debug(f"Successfully connected to future account: {body.account_id}")
                try:
                    account = executor.get_account()
                    if account:
                        logger.debug(f"Successfully retrieved account information for: {body.account_id}")
                        return ApiResponse(
                            code=0,
                            msg="连接成功",
                            data={"connected": True, "balance": account.balance}
                        )
                except Exception as e:
                    logger.warning(f"Failed to retrieve account information: {e}")
                return ApiResponse(code=0, msg="连接成功", data={"connected": True})
            else:
                logger.warning(f"Failed to connect to future account: {body.account_id}")
                return ApiResponse(code=1005, msg="连接失败，请检查账号密码", data={"connected": False})
        except Exception as e:
            logger.error(f"测试连接异常: {e}")
            return ApiResponse(code=1005, msg=f"连接异常: {str(e)}", data={"connected": False})
    except ValueError as e:
        logger.warning(f"Value error testing future account: {e}")
        return ApiResponse(code=1004, msg=str(e), data={"connected": False})
    except Exception as e:
        logger.error(f"测试期货账户失败: {e}")
        return ApiResponse(code=1005, msg="测试失败，请稍后重试", data={"connected": False})


@router.get("/stock", response_model=ApiResponse)
async def get_stock_account(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Getting stock account for user {user.id}")
    # 尝试从缓存获取
    cache_key = f"account:stock:{user.id}"
    cached_data = cache.get(cache_key)
    if cached_data:
        logger.debug(f"Cache hit for stock account: {user.id}")
        return ApiResponse(code=0, msg="success", data=cached_data)
    
    row = db.query(StockAccount).filter(StockAccount.user_id == user.id).first()
    if not row:
        logger.debug(f"No stock account found for user {user.id}, returning default")
        data = {"account_id": "", "broker_id": None, "mode": "sim"}
        # 缓存1小时
        cache.set(cache_key, data, expire=3600)
        return ApiResponse(code=0, msg="success", data=data)
    data = {
        "account_id": row.account_id,
        "broker_id": row.broker_id,
        "mode": row.mode.value,
    }
    # 缓存1小时
    cache.set(cache_key, data, expire=3600)
    logger.debug(f"Returning stock account for user {user.id}")
    return ApiResponse(
        code=0,
        msg="success",
        data=data,
    )


@router.put("/stock", response_model=ApiResponse)
async def put_stock_account(
    body: StockAccountPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Saving stock account for user {user.id}")
    try:
        if not verify_password(body.login_pwd, user.password_hash):
            logger.warning(f"Password verification failed for user {user.id}")
            return ApiResponse(code=1003, msg="密码错误", data=None)
        
        encrypted = encrypt_account_password(body.password)
        row = db.query(StockAccount).filter(StockAccount.user_id == user.id).first()
        if not row:
            logger.debug(f"Creating new stock account for user {user.id}")
            row = StockAccount(
                user_id=user.id,
                account_id=body.account_id,
                password_encrypted=encrypted,
                broker_id=body.broker_id,
                mode=StockMode(body.mode) if body.mode in ("sim", "real") else StockMode.sim,
            )
            db.add(row)
        else:
            logger.debug(f"Updating existing stock account for user {user.id}")
            row.account_id = body.account_id
            row.password_encrypted = encrypted
            row.broker_id = body.broker_id
            row.mode = StockMode(body.mode) if body.mode in ("sim", "real") else StockMode.sim
        db.commit()
        
        # 清除缓存
        cache.delete(f"account:stock:{user.id}")
        logger.debug(f"Cache cleared for stock account: {user.id}")
        
        log_operation(db, user.id, "save_stock_account", {"account_id": body.account_id, "mode": body.mode}, get_client_ip(request))
        logger.debug(f"Stock account saved successfully for user {user.id}")
        return ApiResponse(code=0, msg="success")
    except ValueError as e:
        logger.warning(f"Value error saving stock account: {e}")
        return ApiResponse(code=1004, msg=str(e), data=None)
    except Exception as e:
        logger.error(f"保存股票账户失败: {e}")
        return ApiResponse(code=1005, msg="保存失败，请稍后重试", data=None)


@router.post("/stock/test", response_model=ApiResponse)
def test_stock_account(body: StockAccountTestRequest):
    logger.debug(f"Testing stock account connection: {body.account_id}, broker: {body.broker_id}")
    try:
        if not STOCK_EXECUTOR_AVAILABLE or not get_stock_executor:
            logger.warning("Executor not available for stock account test")
            return ApiResponse(code=1005, msg="执行器不可用", data={"connected": False})
        
        executor = get_stock_executor()
        try:
            logger.debug(f"Connecting to stock account: {body.account_id}, broker: {body.broker_id}")
            # 测试连接时使用实盘模式，验证用户提供的账号和密码
            connected = executor.connect(body.account_id, body.password, is_sim=False, broker_id=body.broker_id)
            if connected:
                logger.debug(f"Successfully connected to stock account: {body.account_id}")
                try:
                    account = executor.get_account()
                    if account:
                        logger.debug(f"Successfully retrieved account information for: {body.account_id}")
                        return ApiResponse(
                            code=0,
                            msg="连接成功",
                            data={"connected": True, "balance": account["balance"]}
                        )
                except Exception as e:
                    logger.warning(f"Failed to retrieve account information: {e}")
                return ApiResponse(code=0, msg="连接成功", data={"connected": True})
            else:
                logger.warning(f"Failed to connect to stock account: {body.account_id}")
                return ApiResponse(code=1005, msg="连接失败，请检查账号密码", data={"connected": False})
        except Exception as e:
            logger.error(f"测试连接异常: {e}")
            return ApiResponse(code=1005, msg=f"连接异常: {str(e)}", data={"connected": False})
    except ValueError as e:
        logger.warning(f"Value error testing stock account: {e}")
        return ApiResponse(code=1004, msg=str(e), data={"connected": False})
    except Exception as e:
        logger.error(f"测试股票账户失败: {e}")
        return ApiResponse(code=1005, msg="测试失败，请稍后重试", data={"connected": False})
