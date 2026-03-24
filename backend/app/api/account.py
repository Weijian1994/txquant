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

router = APIRouter(prefix="/account", tags=["account"])


@router.get("/summary", response_model=ApiResponse)
async def get_account_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # 尝试从缓存获取
    cache_key = f"account:{user.id}"
    cached_data = cache.get(cache_key)
    
    # 总是获取最新的风险度
    risk_degree_sim = cache.get("risk:degree:sim") or 0.0
    risk_degree_real = cache.get("risk:degree:real") or 0.0
    
    if cached_data and isinstance(cached_data, dict):
        cached_data["risk_degree_sim"] = risk_degree_sim
        cached_data["risk_degree_real"] = risk_degree_real
        return ApiResponse(
            code=0,
            msg="success",
            data=cached_data,
        )
    
    # 直接从数据库获取账户信息
    row = db.query(Account).filter(Account.user_id == user.id).first()
    if row:
        data = {
            "total_asset": row.total_asset, 
            "static_balance": row.static_balance or row.total_asset,
            "today_pnl": row.today_pnl or 0,
            "realized_pnl": row.realized_pnl or 0,
            "risk_degree_sim": risk_degree_sim,
            "risk_degree_real": risk_degree_real
        }
        # 实时性：缓存时间缩短至 1 秒
        cache.set(cache_key, data, expire=1)
        return ApiResponse(
            code=0,
            msg="success",
            data=data,
        )
    data = {
        "total_asset": 100000, 
        "static_balance": 100000,
        "today_pnl": 0,
        "realized_pnl": 0,
        "risk_degree_sim": risk_degree_sim,
        "risk_degree_real": risk_degree_real
    }
    # 实时性：缓存时间缩短至 1 秒
    cache.set(cache_key, data, expire=1)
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
    # 尝试从缓存获取
    cache_key = f"account:future:{user.id}"
    cached_data = cache.get(cache_key)
    if cached_data:
        return ApiResponse(code=0, msg="success", data=cached_data)
    
    row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
    if not row:
        data = {"account_id": "", "ctp_app_id": None, "ctp_auth_code": None, "mode": "sim"}
        # 缓存1小时
        cache.set(cache_key, data, expire=3600)
        return ApiResponse(code=0, msg="success", data=data)
    data = {
        "account_id": row.account_id,
        "ctp_app_id": row.ctp_app_id,
        "ctp_auth_code": row.ctp_auth_code,
        "mode": row.mode.value,
    }
    # 缓存1小时
    cache.set(cache_key, data, expire=3600)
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
    try:
        if not verify_password(body.login_pwd, user.password_hash):
            return ApiResponse(code=1003, msg="密码错误", data=None)
        encrypted = encrypt_account_password(body.password)
        row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
        if not row:
            row = FutureAccount(
                user_id=user.id,
                account_id=body.account_id,
                password_encrypted=encrypted,
                ctp_app_id=body.ctp_app_id,
                ctp_auth_code=body.ctp_auth_code,
                mode=FutureMode(body.mode) if body.mode in ("sim", "real") else FutureMode.sim,
            )
            db.add(row)
        else:
            row.account_id = body.account_id
            row.password_encrypted = encrypted
            row.ctp_app_id = body.ctp_app_id
            row.ctp_auth_code = body.ctp_auth_code
            row.mode = FutureMode(body.mode) if body.mode in ("sim", "real") else FutureMode.sim
        db.commit()
        
        # 清除缓存
        cache.delete(f"account:future:{user.id}")
        
        log_operation(db, user.id, "save_future_account", {"account_id": body.account_id, "mode": body.mode}, get_client_ip(request))
        return ApiResponse(code=0, msg="success")
    except ValueError as e:
        return ApiResponse(code=1004, msg=str(e), data=None)
    except Exception as e:
        logger.error(f"保存期货账户失败: {e}")
        return ApiResponse(code=1005, msg="保存失败，请稍后重试", data=None)


@router.post("/future/test", response_model=ApiResponse)
def test_future_account(body: FutureAccountTestRequest):
    try:
        if not EXECUTOR_AVAILABLE or not get_executor:
            return ApiResponse(code=1005, msg="执行器不可用", data={"connected": False})
        
        # 记录CTP参数（供未来扩展使用）
        logger.debug(f"测试连接CTP参数 - App ID: {body.ctp_app_id}, Auth Code: {body.ctp_auth_code}")
        
        executor = get_executor()
        try:
            connected = executor.connect(body.account_id, body.password, is_sim=(body.mode == "sim"))
            if connected:
                try:
                    account = executor.get_account()
                    if account:
                        return ApiResponse(
                            code=0,
                            msg="连接成功",
                            data={"connected": True, "balance": account.balance}
                        )
                except:
                    pass
                return ApiResponse(code=0, msg="连接成功", data={"connected": True})
            else:
                return ApiResponse(code=1005, msg="连接失败，请检查账号密码", data={"connected": False})
        except Exception as e:
            logger.error(f"测试连接异常: {e}")
            return ApiResponse(code=1005, msg=f"连接异常: {str(e)}", data={"connected": False})
    except ValueError as e:
        return ApiResponse(code=1004, msg=str(e), data={"connected": False})
    except Exception as e:
        logger.error(f"测试期货账户失败: {e}")
        return ApiResponse(code=1005, msg="测试失败，请稍后重试", data={"connected": False})


@router.get("/stock", response_model=ApiResponse)
async def get_stock_account(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 尝试从缓存获取
    cache_key = f"account:stock:{user.id}"
    cached_data = cache.get(cache_key)
    if cached_data:
        return ApiResponse(code=0, msg="success", data=cached_data)
    
    row = db.query(StockAccount).filter(StockAccount.user_id == user.id).first()
    if not row:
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
    try:
        if not verify_password(body.login_pwd, user.password_hash):
            return ApiResponse(code=1003, msg="密码错误", data=None)
        encrypted = encrypt_account_password(body.password)
        row = db.query(StockAccount).filter(StockAccount.user_id == user.id).first()
        if not row:
            row = StockAccount(
                user_id=user.id,
                account_id=body.account_id,
                password_encrypted=encrypted,
                broker_id=body.broker_id,
                mode=StockMode(body.mode) if body.mode in ("sim", "real") else StockMode.sim,
            )
            db.add(row)
        else:
            row.account_id = body.account_id
            row.password_encrypted = encrypted
            row.broker_id = body.broker_id
            row.mode = StockMode(body.mode) if body.mode in ("sim", "real") else StockMode.sim
        db.commit()
        
        # 清除缓存
        cache.delete(f"account:stock:{user.id}")
        
        log_operation(db, user.id, "save_stock_account", {"account_id": body.account_id, "mode": body.mode}, get_client_ip(request))
        return ApiResponse(code=0, msg="success")
    except ValueError as e:
        return ApiResponse(code=1004, msg=str(e), data=None)
    except Exception as e:
        logger.error(f"保存股票账户失败: {e}")
        return ApiResponse(code=1005, msg="保存失败，请稍后重试", data=None)


@router.post("/stock/test", response_model=ApiResponse)
def test_stock_account(body: StockAccountTestRequest):
    try:
        if not STOCK_EXECUTOR_AVAILABLE or not get_stock_executor:
            return ApiResponse(code=1005, msg="执行器不可用", data={"connected": False})
        
        executor = get_stock_executor()
        try:
            # 测试连接时使用实盘模式，验证用户提供的账号和密码
            connected = executor.connect(body.account_id, body.password, is_sim=False, broker_id=body.broker_id)
            if connected:
                try:
                    account = executor.get_account()
                    if account:
                        return ApiResponse(
                            code=0,
                            msg="连接成功",
                            data={"connected": True, "balance": account["balance"]}
                        )
                except:
                    pass
                return ApiResponse(code=0, msg="连接成功", data={"connected": True})
            else:
                return ApiResponse(code=1005, msg="连接失败，请检查账号密码", data={"connected": False})
        except Exception as e:
            logger.error(f"测试连接异常: {e}")
            return ApiResponse(code=1005, msg=f"连接异常: {str(e)}", data={"connected": False})
    except ValueError as e:
        return ApiResponse(code=1004, msg=str(e), data={"connected": False})
    except Exception as e:
        logger.error(f"测试股票账户失败: {e}")
        return ApiResponse(code=1005, msg="测试失败，请稍后重试", data={"connected": False})
