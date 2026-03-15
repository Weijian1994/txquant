from typing import Any, Optional
from fastapi import Request
from sqlalchemy.orm import Session

from app.models.operation_log import OperationLog


def get_client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None or request.client is None:
        return None
    return getattr(request.client, "host", None)


def log_operation(
    db: Session,
    user_id: int,
    op_type: str,
    details: Optional[dict[str, Any]] = None,
    ip: Optional[str] = None,
) -> None:
    """写入操作日志，details 中不记录明文密码。"""
    if details is not None:
        details = {k: v for k, v in details.items() if k not in ("password", "login_pwd", "old_pwd", "new_pwd")}
    db.add(OperationLog(user_id=user_id, op_type=op_type, details=details, ip=ip))
    db.commit()
