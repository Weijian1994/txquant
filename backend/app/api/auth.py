from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.auth import LoginRequest
from app.core.deps import get_current_user
from app.core.security import verify_password, get_password_hash, create_access_token
from app.core.operation_log import get_client_ip, log_operation
from app.config import settings
from app.core.login_limit import record_failure, clear_failures
from app.schemas.user import PasswordPutRequest

router = APIRouter(prefix="/auth", tags=["auth"])


def _login_rate_limit_enabled() -> bool:
    return getattr(settings, "login_rate_limit_enabled", False)


@router.get("/status")
def auth_status():
    """登录排查：确认当前后端限流状态。"""
    return {"ok": True, "rate_limit_enabled": _login_rate_limit_enabled()}


@router.put("/password", response_model=ApiResponse)
def put_password(
    body: PasswordPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(body.password, user.password_hash):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    if not verify_password(body.old_pwd, user.password_hash):
        return ApiResponse(code=1003, msg="原密码错误", data=None)
    user.password_hash = get_password_hash(body.new_pwd)
    db.commit()
    log_operation(db, user.id, "change_password", {}, get_client_ip(request))
    return ApiResponse(code=0, msg="success")


@router.post("/login")
def login(request_body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    user = db.query(User).filter(User.username == request_body.username).first()
    if not user or not verify_password(request_body.password, user.password_hash):
        record_failure(ip)
        return ApiResponse(code=1003, msg="用户名或密码错误", data=None)
    clear_failures(ip)
    log_operation(db, user.id, "login", {"username": request_body.username}, ip)
    token = create_access_token(data={"sub": str(user.id)})
    return ApiResponse(code=0, msg="success", data={"token": token})
