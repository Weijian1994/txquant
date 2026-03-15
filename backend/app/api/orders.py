from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User
from app.models.order import Order
from app.schemas.common import ApiResponse
from app.core.deps import get_current_user
from datetime import datetime

router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("", response_model=ApiResponse)
def get_orders(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    rows = db.query(Order).filter(Order.user_id == user.id, Order.created_at >= today_start).order_by(Order.created_at.desc()).limit(100).all()
    data = [
        {
            "id": r.id,
            "order_id": r.order_id,
            "symbol": r.symbol,
            "direction": r.direction.value if r.direction else None,
            "volume": r.volume,
            "price": r.price,
            "status": r.status.value if r.status else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return ApiResponse(code=0, msg="success", data=data)
