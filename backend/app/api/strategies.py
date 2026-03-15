import re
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

router = APIRouter(prefix="/strategies", tags=["strategies"])

# 期货合约：2 字母 + 4 数字，如 rb2505
FUTURE_CODE_RE = re.compile(r"^[a-zA-Z]{2}\d{4}$")
# 股票：6 位数字 + .SH/.SZ
STOCK_CODE_RE = re.compile(r"^\d{6}\.(?:SH|SZ)$")


def _require_password(user: User, password: str) -> bool:
    return verify_password(password, user.password_hash)


def _validate_symbol_code(code: str, market: str) -> bool:
    if market == "future":
        return bool(FUTURE_CODE_RE.match(code.strip()))
    if market == "stock":
        return bool(STOCK_CODE_RE.match(code.strip()))
    return False


@router.get("", response_model=ApiResponse)
def get_strategies(
    db: Session = Depends(get_db),
    user_id: int = Depends(get_current_user_id),
):
    row = db.query(Strategy).filter(Strategy.user_id == user_id).first()
    if not row:
        default = {"symbols": [], "risk": {"max_position_per_symbol": 10, "daily_loss_limit": 5000}, "status": "paused"}
        return ApiResponse(code=0, msg="success", data=default)
    data = dict(row.config) if isinstance(row.config, dict) else {"symbols": [], "risk": {"max_position_per_symbol": 10, "daily_loss_limit": 5000}}
    data.setdefault("symbols", [])
    data.setdefault("risk", {"max_position_per_symbol": 10, "daily_loss_limit": 5000})
    data["status"] = row.status.value
    return ApiResponse(code=0, msg="success", data=data)


@router.put("", response_model=ApiResponse)
def put_strategies(
    body: StrategiesPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not _require_password(user, body.password):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    for s in body.config.symbols:
        if not _validate_symbol_code(s.code, s.market):
            return ApiResponse(code=1001, msg=f"品种代码格式错误: {s.code}（期货如 rb2505，股票如 600519.SH）", data=None)
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    config = body.config.model_dump()
    if not row:
        row = Strategy(user_id=user.id, config=config)
        db.add(row)
    else:
        row.config = config
    db.commit()
    db.refresh(row)
    log_operation(db, user.id, "save_strategy", {"symbols_count": len(body.config.symbols)}, get_client_ip(request))
    return ApiResponse(code=0, msg="success", data=row.config)


@router.post("/start-all", response_model=ApiResponse)
def start_all(
    body: StrategiesStartRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not _require_password(user, body.password):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    if not row:
        row = Strategy(user_id=user.id, config={"symbols": [], "risk": {"max_position_per_symbol": 10, "daily_loss_limit": 5000}}, status=StrategyStatus.running)
        db.add(row)
    else:
        row.status = StrategyStatus.running
    db.commit()
    log_operation(db, user.id, "strategy_start", {}, get_client_ip(request))
    return ApiResponse(code=0, msg="success")


@router.post("/pause-all", response_model=ApiResponse)
def pause_all(
    body: StrategiesStartRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not _require_password(user, body.password):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    row = db.query(Strategy).filter(Strategy.user_id == user.id).first()
    if row:
        row.status = StrategyStatus.paused
        db.commit()
    log_operation(db, user.id, "strategy_pause", {}, get_client_ip(request))
    return ApiResponse(code=0, msg="success")
