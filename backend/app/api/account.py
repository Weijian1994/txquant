from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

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
    risk_degree_sim = cache.get(f"risk:degree:sim:{user.id}") or 0.0
    risk_degree_real = cache.get(f"risk:degree:real:{user.id}") or 0.0
    
    # 基础账户数据
    from app.config import settings
    static_balance = settings.default_initial_balance  # 默认初始资金
    realized_pnl = 0.0
    
    # 尝试获取账户数据，但如果表不存在或没有记录，使用默认值
    try:
        from app.models.account import Account
        row = db.query(Account).filter(Account.user_id == user.id).first()
        if row:
            static_balance = getattr(row, 'static_balance', settings.default_initial_balance) or settings.default_initial_balance
            realized_pnl = getattr(row, 'realized_pnl', 0.0) or 0.0
    except Exception as e:
        # 表不存在或其他错误，使用默认值
        pass
    
    # 获取实时持仓数据并计算浮动盈亏
    from app.models.position import Position
    positions = db.query(Position).filter(Position.user_id == user.id).all()
    
    total_floating_pnl_asset = 0.0
    total_floating_pnl_today = 0.0
    from app.services.trading_rules import TradingRules
    from datetime import datetime
    now = datetime.now()
    
    # 检查是否是交易时间
    is_trading_time = not TradingRules.is_market_closed()
    
    for pos in positions:
        symbol = pos.symbol.split('.')[-1] if '.' in pos.symbol else pos.symbol
        
        price_data = cache.get(f"price:{symbol}")
        current_price = price_data.get("price") if price_data else pos.current_price
        
        # 如果不是交易时间，使用持仓的当前价格（通常是上次收盘价格）
        if not is_trading_time:
            current_price = pos.current_price
        
        if current_price and pos.entry_price:
            multiplier = TradingRules.get_multiplier(symbol)
            direction = pos.direction or "long"
            
            pnl = 0.0
            if direction == "long" or direction == 1 or direction == "BUY":
                pnl = (current_price - pos.entry_price) * pos.volume * multiplier
            else:
                pnl = (pos.entry_price - current_price) * pos.volume * multiplier
            
            # 计算开仓手续费 (基于名义价值)
            # 判断是否为今日开仓
            is_today_open = pos.updated_at and pos.updated_at.date() == now.date()
            
            open_fee = TradingRules.calculate_fee(symbol, pos.volume, pos.entry_price, is_open=True)
            
            # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
            # 总资产和今日盈亏都扣除开仓手续费
            floating_pnl_for_asset = pnl - open_fee
            floating_pnl_for_today = pnl - open_fee
            
            total_floating_pnl_asset += floating_pnl_for_asset
            total_floating_pnl_today += floating_pnl_for_today
    
    data = {
        "total_asset": static_balance + total_floating_pnl_asset, 
        "static_balance": static_balance,
        "today_pnl": realized_pnl + total_floating_pnl_today,
        "realized_pnl": realized_pnl,
        "floating_pnl": total_floating_pnl_today,
        "risk_degree_sim": risk_degree_sim,
        "risk_degree_real": risk_degree_real,
        "is_trading_time": is_trading_time
    }
    
    # 缓存实时计算结果
    cache.set(f"account:{user.id}", data, expire=5)
    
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
