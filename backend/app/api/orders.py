from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
import logging

from app.db import get_db
from app.models.user import User
from app.models.order import Order, OrderStatus
from app.schemas.common import ApiResponse
from app.core.deps import get_current_user
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

router = APIRouter(prefix="/orders", tags=["orders"])
logger = logging.getLogger(__name__)

# 延迟导入executor，避免循环导入
try:
    from executor.future_executor import get_executor
    EXECUTOR_AVAILABLE = True
except ImportError as e:
    get_executor = None
    EXECUTOR_AVAILABLE = False
    logger.warning(f"Executor模块不可用，撤单功能将被禁用: {e}")


@router.get("", response_model=ApiResponse)
def get_orders(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 查询最近一周的订单记录
    one_week_ago = datetime.now() - timedelta(days=7)
    rows = db.query(Order).filter(Order.user_id == user.id, Order.created_at >= one_week_ago).order_by(Order.created_at.desc()).limit(100).all()
    
    # 尝试从TQSDK同步订单信息
    try:
        from executor.future_executor import get_executor
        executor = get_executor()
        if executor and executor.connected:
            executor.user_id = user.id
            executor.sync_to_db(db)
            db.commit()
            # 重新查询订单记录
            rows = db.query(Order).filter(Order.user_id == user.id, Order.created_at >= one_week_ago).order_by(Order.created_at.desc()).limit(100).all()
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"同步订单信息失败: {e}")
    
    # 检查订单是否过期（超过当日的未成交订单视为过期）
    # 期货交易中委托订单通常是当日有效，非交易时段未成交的订单会自动失效
    # 考虑时区问题，使用本地时间（北京时间）进行判断
    beijing_timezone = ZoneInfo("Asia/Shanghai")
    today_start = datetime.now(beijing_timezone).replace(hour=0, minute=0, second=0, microsecond=0)
    data = []
    for r in rows:
        # 检查订单是否过期
        try:
            # 处理时区，确保 r.created_at 是带时区的
            if r.created_at.tzinfo is None:
                # 假设数据库中的时间是北京时区的本地时间
                order_time = r.created_at.replace(tzinfo=beijing_timezone)
            else:
                # 如果已经带有时区，转换为北京时区
                order_time = r.created_at.astimezone(beijing_timezone)
            
            # 检查订单是否在今天之前创建且状态为未成交
            is_expired = order_time < today_start and r.status in [OrderStatus.pending, OrderStatus.submitted, OrderStatus.partial_filled]
        except Exception as e:
            # 异常情况下，使用更简单的判断逻辑
            # 直接比较日期部分（忽略时区）
            order_date = r.created_at.date()
            today_date = today_start.date()
            is_expired = order_date < today_date and r.status in [OrderStatus.pending, OrderStatus.submitted, OrderStatus.partial_filled]
        
        data.append({
            "id": r.id,
            "order_id": r.order_id,
            "symbol": r.symbol,
            "direction": r.direction.value if r.direction else None,
            "volume": r.volume,
            "price": r.price,
            "status": r.status.value if r.status else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "is_expired": is_expired
        })
    return ApiResponse(code=0, msg="success", data=data)


@router.post("/{order_id}/cancel", response_model=ApiResponse)
def cancel_order(
    order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """撤单
    
    使用数据库事务确保数据一致性，使用行级锁防止并发修改。
    如果数据库中找不到订单，尝试通过TQSDK直接撤单（订单可能通过其他渠道下单）。
    """
    try:
        # 检查执行器是否可用
        if not EXECUTOR_AVAILABLE or get_executor is None:
            logger.error("执行器模块不可用或未初始化")
            return ApiResponse(code=1005, msg="系统错误，交易执行器不可用", data=None)
        
        executor = get_executor()
        
        # 使用数据库事务和行级锁
        try:
            # 查找订单并加锁（使用with_for_update防止并发修改）
            order = db.query(Order).filter(
                Order.order_id == order_id, 
                Order.user_id == user.id
            ).with_for_update().first()
            
            if not order:
                # 数据库中找不到订单，尝试直接通过TQSDK撤单
                # 订单可能通过其他渠道（如期货公司App）下单，存在于期货公司服务器上
                logger.info(f"数据库中未找到订单 {order_id}，尝试通过TQSDK直接撤单")
                cancel_result = executor.cancel_order(order_id)
                
                if cancel_result:
                    logger.info(f"用户 {user.id} 通过TQSDK直接撤单成功: {order_id}")
                    return ApiResponse(code=0, msg="撤单成功", data={"order_id": order_id})
                else:
                    logger.warning(f"用户 {user.id} 通过TQSDK撤单失败，订单可能不存在: {order_id}")
                    return ApiResponse(code=1001, msg="订单不存在", data=None)
            
            # 检查订单状态 - 允许撤单的状态：pending, submitted, partial_filled
            if order.status not in [OrderStatus.pending, OrderStatus.submitted, OrderStatus.partial_filled]:
                db.rollback()
                return ApiResponse(code=1002, msg="订单状态不允许撤单", data=None)
            
            # 调用执行器撤单
            cancel_result = executor.cancel_order(order_id)
            
            if cancel_result:
                # 更新订单状态
                order.status = OrderStatus.canceled
                db.commit()
                
                logger.info(f"用户 {user.id} 成功撤单: {order_id}")
                return ApiResponse(code=0, msg="撤单成功", data={"order_id": order_id})
            else:
                db.rollback()
                logger.warning(f"用户 {user.id} 撤单失败: {order_id}")
                return ApiResponse(code=1003, msg="撤单失败", data=None)
        except Exception as e:
            db.rollback()
            logger.error(f"撤单操作异常: {e}")
            return ApiResponse(code=1004, msg="撤单失败，请稍后重试", data=None)
    except Exception as e:
        logger.error(f"撤单失败: {e}")
        return ApiResponse(code=1004, msg="撤单失败，请稍后重试", data=None)
