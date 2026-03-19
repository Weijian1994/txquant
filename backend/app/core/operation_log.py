from typing import Any, Optional, Dict
from fastapi import Request
from sqlalchemy.orm import Session
import time

from app.models.operation_log import OperationLog
from app.core.logging import sensitive_log


def get_client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None or request.client is None:
        return None
    return getattr(request.client, "host", None)


def get_user_agent(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    return request.headers.get("User-Agent", None)


def log_operation(
    db: Session,
    user_id: int,
    op_type: str,
    details: Optional[Dict[str, Any]] = None,
    ip: Optional[str] = None,
    user_agent: Optional[str] = None,
    result: Optional[str] = None,
    duration: Optional[float] = None,
) -> None:
    """写入操作日志，details 中不记录明文密码。"""
    if details is not None:
        # 脱敏处理
        details = {k: v for k, v in details.items() if k not in ("password", "login_pwd", "old_pwd", "new_pwd")}
        for key, value in details.items():
            if isinstance(value, str) and any(sensitive in key.lower() for sensitive in ['password', 'token', 'secret']):
                details[key] = '***'
    
    # 尝试不同的方式插入日志，以适应不同的数据库表结构
    try:
        # 首先尝试只使用基本字段创建OperationLog
        # 这样可以确保即使表结构不完整也能插入成功
        log_entry = OperationLog(
            user_id=user_id, 
            op_type=op_type, 
            details=details, 
            ip=ip
        )
        
        # 不要尝试添加可选字段，避免表结构不匹配的问题
        # 直接插入基本字段版本
        db.add(log_entry)
        db.commit()
    except Exception as e:
        # 如果仍然失败，记录错误但不影响主流程
        sensitive_log(f"记录操作日志失败: {str(e)}")
        try:
            db.rollback()
        except:
            pass

# 操作日志装饰器
def operation_log(op_type: str):
    """操作日志装饰器"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            # 获取请求对象和数据库会话
            request = None
            db = None
            for arg in args:
                if isinstance(arg, Request):
                    request = arg
                elif hasattr(arg, "add") and hasattr(arg, "commit"):
                    db = arg
            
            # 开始时间
            start_time = time.time()
            
            try:
                # 执行函数
                result = func(*args, **kwargs)
                # 计算耗时
                duration = time.time() - start_time
                
                # 记录成功日志
                if db and hasattr(kwargs, "user") and kwargs.get("user"):
                    user = kwargs.get("user")
                    log_operation(
                        db=db,
                        user_id=user.id,
                        op_type=op_type,
                        details={"args": args, "kwargs": kwargs},
                        ip=get_client_ip(request),
                        user_agent=get_user_agent(request),
                        result="success",
                        duration=duration
                    )
                return result
            except Exception as e:
                # 计算耗时
                duration = time.time() - start_time
                
                # 记录失败日志
                if db and hasattr(kwargs, "user") and kwargs.get("user"):
                    user = kwargs.get("user")
                    log_operation(
                        db=db,
                        user_id=user.id,
                        op_type=op_type,
                        details={"args": args, "kwargs": kwargs, "error": str(e)},
                        ip=get_client_ip(request),
                        user_agent=get_user_agent(request),
                        result="error",
                        duration=duration
                    )
                raise
        return wrapper
    return decorator
