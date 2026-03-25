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
from app.core.login_limit import record_failure, clear_failures, is_blocked, is_registration_limited, record_registration
from app.schemas.user import PasswordPutRequest

router = APIRouter(prefix="/auth", tags=["auth"])


def _login_rate_limit_enabled() -> bool:
    return getattr(settings, "login_rate_limit_enabled", False)


@router.get("/status")
def auth_status():
    """登录排查：确认当前后端限流状态。
    
    Returns:
        dict: 包含限流状态的响应
    """
    return {"ok": True, "rate_limit_enabled": _login_rate_limit_enabled()}


@router.put("/password", response_model=ApiResponse)
def put_password(
    body: PasswordPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """修改用户密码
    
    Args:
        body: 包含原密码和新密码的请求体
        request: HTTP请求对象
        db: 数据库会话
        user: 当前登录用户
    
    Returns:
        ApiResponse: 操作结果响应
    """
    if not verify_password(body.old_pwd, user.password_hash):
        return ApiResponse(code=1003, msg="原密码错误", data=None)
    user.password_hash = get_password_hash(body.new_pwd)
    db.commit()
    log_operation(db, user.id, "change_password", {}, get_client_ip(request))
    return ApiResponse(code=0, msg="success")


@router.post("/login")
def login(request_body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """用户登录
    
    Args:
        request_body: 包含用户名和密码的登录请求
        request: HTTP请求对象
        db: 数据库会话
    
    Returns:
        ApiResponse: 包含JWT令牌的登录响应
    """
    ip = get_client_ip(request)
    
    # 检查是否因失败次数过多被锁定
    if is_blocked(ip):
        return ApiResponse(code=9000, msg="登录失败次数过多，请15分钟后再试", data=None)
        
    user = db.query(User).filter(User.username == request_body.username).first()
    if not user or not verify_password(request_body.password, user.password_hash):
        record_failure(ip)
        return ApiResponse(code=1003, msg="用户名或密码错误", data=None)
    clear_failures(ip)
    log_operation(db, user.id, "login", {"username": request_body.username}, ip)
    token = create_access_token(data={"sub": str(user.id)})
    return ApiResponse(code=0, msg="success", data={"token": token})


@router.post("/register")
def register(request_body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """用户注册
    
    Args:
        request_body: 包含用户名 and 密码的注册请求
        request: HTTP请求对象
        db: 数据库会话
    
    Returns:
        ApiResponse: 包含JWT令牌的注册响应
    """
    ip = get_client_ip(request)
    
    # 检查注册限流
    if is_registration_limited(ip):
        return ApiResponse(code=9001, msg="注册过于频繁，请稍后再试", data=None)
        
    # 检查用户名是否已存在
    existing_user = db.query(User).filter(User.username == request_body.username).first()
    if existing_user:
        return ApiResponse(code=1001, msg="username already exists", data=None)
    
    # 检查密码复杂度
    password = request_body.password
    if len(password) < 8:
        return ApiResponse(code=1002, msg="密码长度至少为8个字符", data=None)
    if not any(c.isupper() for c in password):
        return ApiResponse(code=1002, msg="密码必须包含至少一个大写字母", data=None)
    if not any(c.islower() for c in password):
        return ApiResponse(code=1002, msg="密码必须包含至少一个小写字母", data=None)
    if not any(c.isdigit() for c in password):
        return ApiResponse(code=1002, msg="密码必须包含至少一个数字", data=None)
    if not any(c in "!@#$%^&*()_+-=[]{};':\"\\|,.<>/? " for c in password):
        return ApiResponse(code=1002, msg="密码必须包含至少一个特殊字符", data=None)
    
    # 创建新用户
    new_user = User(
        username=request_body.username,
        password_hash=get_password_hash(request_body.password)
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    # 记录操作日志
    ip = get_client_ip(request)
    record_registration(ip)
    log_operation(db, new_user.id, "register", {"username": request_body.username}, ip)
    
    # 生成token
    token = create_access_token(data={"sub": str(new_user.id)})
    return ApiResponse(code=0, msg="success", data={"token": token})
