from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List

from app.db import get_db
from app.models.user import User
from app.models.position import Position
from app.schemas.common import ApiResponse
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.core.operation_log import get_client_ip, log_operation

# 延迟导入，避免启动时失败
try:
    from executor.future_executor import get_executor
    EXECUTOR_AVAILABLE = True
except Exception as e:
    print(f"❌ 导入FutureExecutor失败: {e}")
    EXECUTOR_AVAILABLE = False
    get_executor = None

router = APIRouter(prefix="/positions", tags=["positions"])


class PositionsCloseRequest(BaseModel):
    symbols: List[str]
    password: str


@router.get("", response_model=ApiResponse)
def get_positions(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if EXECUTOR_AVAILABLE and get_executor:
        executor = get_executor()
        if executor.connected:
            try:
                from app.models.position import Position as PositionModel
                from app.models.account import Account as AccountModel
                executor.sync_to_db(db)
            except Exception as e:
                print(f"同步持仓到数据库失败: {e}")
    
    rows = db.query(Position).filter(Position.user_id == user.id).order_by(Position.updated_at.desc()).all()
    data = [
        {
            "symbol": r.symbol,
            "direction": r.direction.value if r.direction else "long",
            "volume": r.volume,
            "entry_price": r.entry_price,
            "current_price": r.current_price,
            "unrealized_pnl": r.unrealized_pnl,
            "market": r.market.value if r.market else "future",
        }
        for r in rows
    ]
    return ApiResponse(code=0, msg="success", data=data)


@router.post("/close", response_model=ApiResponse)
def close_positions(
    body: PositionsCloseRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(body.password, user.password_hash):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    
    if not EXECUTOR_AVAILABLE or not get_executor:
        return ApiResponse(code=1005, msg="执行器不可用", data=None)
    
    executor = get_executor()
    if not executor.connected:
        from app.models.account import FutureAccount
        future_account = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
        if not future_account:
            return ApiResponse(code=1006, msg="请先绑定期货账户", data=None)
        
        from app.core.encrypt import decrypt_account_password
        password = decrypt_account_password(future_account.password_encrypted)
        connected = executor.connect(future_account.account_id, password, is_sim=True)
        if not connected:
            return ApiResponse(code=1007, msg="连接期货账户失败", data=None)
    
    results = []
    for symbol in body.symbols:
        order = executor.close_position(symbol)
        results.append({
            "symbol": symbol,
            "success": order is not None,
            "order_id": order.order_id if order else None
        })
    
    try:
        executor.sync_to_db(db)
    except Exception as e:
        print(f"同步数据失败: {e}")
    
    log_operation(db, user.id, "close_positions", {"symbols": body.symbols, "results": results}, get_client_ip(request))
    return ApiResponse(code=0, msg="success", data={"results": results})
