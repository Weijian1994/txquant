from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User
from app.models.account import FutureAccount, FutureMode, Account
from app.schemas.common import ApiResponse
from app.schemas.account import FutureAccountPutRequest, FutureAccountTestRequest
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.core.encrypt import encrypt_account_password, decrypt_account_password
from app.core.operation_log import get_client_ip, log_operation

# 延迟导入，避免启动时失败
try:
    from executor.future_executor import get_executor
    EXECUTOR_AVAILABLE = True
except Exception as e:
    print(f"❌ 导入FutureExecutor失败: {e}")
    EXECUTOR_AVAILABLE = False
    get_executor = None

router = APIRouter(prefix="/account", tags=["account"])


@router.get("/summary", response_model=ApiResponse)
def get_account_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if EXECUTOR_AVAILABLE and get_executor:
        executor = get_executor()
        if executor.connected:
            try:
                account = executor.get_account()
                if account:
                    total_asset = account.balance + account.float_profit
                    today_pnl = getattr(account, 'today_profit', 0)
                    return ApiResponse(
                        code=0,
                        msg="success",
                        data={"total_asset": total_asset, "today_pnl": today_pnl},
                    )
            except Exception as e:
                print(f"获取实时账户信息失败: {e}")
    
    row = db.query(Account).filter(Account.user_id == user.id).first()
    if row:
        return ApiResponse(
            code=0,
            msg="success",
            data={"total_asset": row.total_asset, "today_pnl": row.today_pnl or 0},
        )
    return ApiResponse(
        code=0,
        msg="success",
        data={"total_asset": 100000, "today_pnl": 0},
    )


@router.get("/future", response_model=ApiResponse)
def get_future_account(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
    if not row:
        return ApiResponse(code=0, msg="success", data={"account_id": "", "mode": "sim"})
    return ApiResponse(
        code=0,
        msg="success",
        data={"account_id": row.account_id, "mode": row.mode.value},
    )


@router.put("/future", response_model=ApiResponse)
def put_future_account(
    body: FutureAccountPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(body.login_pwd, user.password_hash):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    encrypted = encrypt_account_password(body.password)
    row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
    if not row:
        row = FutureAccount(
            user_id=user.id,
            account_id=body.account_id,
            password_encrypted=encrypted,
            mode=FutureMode(body.mode) if body.mode in ("sim",) else FutureMode.sim,
        )
        db.add(row)
    else:
        row.account_id = body.account_id
        row.password_encrypted = encrypted
        row.mode = FutureMode(body.mode) if body.mode in ("sim",) else FutureMode.sim
    db.commit()
    log_operation(db, user.id, "save_future_account", {"account_id": body.account_id, "mode": body.mode}, get_client_ip(request))
    return ApiResponse(code=0, msg="success")


@router.post("/future/test", response_model=ApiResponse)
def test_future_account(body: FutureAccountTestRequest):
    if not EXECUTOR_AVAILABLE or not get_executor:
        return ApiResponse(code=1005, msg="执行器不可用", data={"connected": False})
    
    executor = get_executor()
    try:
        connected = executor.connect(body.account_id, body.password, is_sim=True)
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
        print(f"测试连接异常: {e}")
        return ApiResponse(code=1005, msg=f"连接异常: {str(e)}", data={"connected": False})
