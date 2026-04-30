from fastapi import APIRouter, Depends, Query, Body
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timedelta
import logging
from zoneinfo import ZoneInfo

from app.db import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.order import FutureOrderCreateRequest
from app.core.deps import get_current_user
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/orders_v2", tags=["orders_v2"])

# 延迟导入executor，避免循环导入
try:
    from executor.future_executor import get_executor
    EXECUTOR_AVAILABLE = True
except ImportError as e:
    get_executor = None
    EXECUTOR_AVAILABLE = False
    logger.warning(f"Executor模块不可用，委托单记录功能将被禁用: {e}")


@router.get("", response_model=ApiResponse)
async def get_orders(
    start_time: Optional[str] = Query(None, description="开始时间，格式：YYYY-MM-DD HH:MM:SS"),
    end_time: Optional[str] = Query(None, description="结束时间，格式：YYYY-MM-DD HH:MM:SS"),
    symbol: Optional[str] = Query(None, description="合约代码"),
    status: Optional[str] = Query(None, description="委托单状态，可选值：ALIVE/FINISHED/CANCELED"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """获取委托单记录
    
    - **start_time**: 开始时间，格式：YYYY-MM-DD HH:MM:SS
    - **end_time**: 结束时间，格式：YYYY-MM-DD HH:MM:SS
    - **symbol**: 合约代码，为空则查询所有合约
    - **status**: 委托单状态，可选值：ALIVE/FINISHED/CANCELED
    
    返回从TQSDK获取的委托单记录列表，包含委托时间、合约、方向、开平、价格、数量、状态等信息
    """
    try:
        def _normalize_symbol(s: Optional[str]) -> str:
            if not s:
                return ""
            return s.split(".")[-1]

        def _parse_dt(value) -> datetime:
            if isinstance(value, datetime):
                return value
            if isinstance(value, (int, float)):
                ts = float(value)
                if ts > 1e18:
                    ts = ts / 1e9
                elif ts > 1e15:
                    ts = ts / 1e6
                elif ts > 1e12:
                    ts = ts / 1e3
                return datetime.fromtimestamp(ts)
            if isinstance(value, str):
                try:
                    return datetime.fromisoformat(value.replace("Z", "+00:00"))
                except Exception:
                    pass
                try:
                    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
            return datetime.now()

        def _normalize_status(s: Optional[str]) -> str:
            if not s:
                return ""
            return s

        # 检查执行器是否可用
        if not EXECUTOR_AVAILABLE or get_executor is None:
            if settings.debug_mock_tq_records and settings.app_env != "prod":
                logger.warning("执行器模块不可用，已启用 mock 委托单记录返回（dev/test）")
                order_records = []
                statuses = ["FINISHED", "FINISHED", "ALIVE"]
                for i in range(10):
                    insert_time = (datetime.now() - timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
                    # 生成模拟数据，符合天勤SDK的状态逻辑
                    # ALIVE: 未成交或部分成交
                    # FINISHED: 全部成交或已撤单
                    if i % 3 == 2:  # ALIVE状态
                        volume_orign = 1.0
                        # 部分成交：volume_left < volume_orign
                        if i % 2 == 0:
                            volume_left = 0.5
                        else:
                            # 未成交：volume_left == volume_orign
                            volume_left = volume_orign
                    else:  # FINISHED状态
                        volume_orign = 1.0
                        # 全部成交：volume_left == 0
                        if i % 2 == 0:
                            volume_left = 0.0
                        else:
                            # 已撤单：volume_left > 0
                            volume_left = volume_orign
                    order_records.append({
                        "order_id": f"order_{i}",
                        "symbol": "SHFE.cu2403" if i % 2 == 0 else "DCE.m2403",
                        "direction": "BUY" if i % 2 == 0 else "SELL",
                        "offset": "OPEN" if i % 2 == 0 else "CLOSE",
                        "limit_price": 68000.0 + i * 10,
                        "volume_orign": volume_orign,
                        "volume_left": volume_left,
                        "status": statuses[i % 3],
                        "insert_time": insert_time,
                        "exchange_order_id": f"exchange_{i}"
                    })
                if start_time:
                    start_dt = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
                    order_records = [o for o in order_records if datetime.strptime(o["insert_time"], "%Y-%m-%d %H:%M:%S") >= start_dt]
                if end_time:
                    end_dt = datetime.strptime(end_time, "%Y-%m-%d %H:%M:%S")
                    order_records = [o for o in order_records if datetime.strptime(o["insert_time"], "%Y-%m-%d %H:%M:%S") <= end_dt]
                if status:
                    if status == "ALIVE":
                        # 未成交和部分成交：status == "ALIVE"
                        order_records = [o for o in order_records if o["status"] == status]
                    elif status == "PARTIAL":
                        # 部分成交：status == "ALIVE" 且 0 < volume_left < volume_orign
                        order_records = [o for o in order_records if o["status"] == "ALIVE" and o["volume_left"] > 0 and o["volume_left"] < o["volume_orign"]]
                    elif status == "FINISHED":
                        # 全部成交：status == "FINISHED" 且 volume_left == 0
                        order_records = [o for o in order_records if o["status"] == status and o["volume_left"] == 0]
                    elif status == "CANCELLED":
                        # 已撤单：status == "FINISHED" 且 volume_left > 0
                        order_records = [o for o in order_records if o["status"] == "FINISHED" and o["volume_left"] > 0]
                return ApiResponse(code=0, msg="success", data={"orders": order_records, "total": len(order_records)})

            logger.error("执行器模块不可用或未初始化")
            return ApiResponse(code=1005, msg="系统错误，交易执行器不可用", data=None)
        
        # 获取执行器
        executor = get_executor()
        if not executor or not executor.connected:
            if settings.debug_mock_tq_records and settings.app_env != "prod":
                logger.warning("执行器未连接，已启用 mock 委托单记录返回（dev/test）")
                order_records = []
                statuses = ["FINISHED", "FINISHED", "ALIVE"]
                for i in range(10):
                    insert_time = (datetime.now() - timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
                    # 生成模拟数据，符合天勤SDK的状态逻辑
                    # ALIVE: 未成交或部分成交
                    # FINISHED: 全部成交或已撤单
                    if i % 3 == 2:  # ALIVE状态
                        volume_orign = 1.0
                        # 部分成交：volume_left < volume_orign
                        if i % 2 == 0:
                            volume_left = 0.5
                        else:
                            # 未成交：volume_left == volume_orign
                            volume_left = volume_orign
                    else:  # FINISHED状态
                        volume_orign = 1.0
                        # 全部成交：volume_left == 0
                        if i % 2 == 0:
                            volume_left = 0.0
                        else:
                            # 已撤单：volume_left > 0
                            volume_left = volume_orign
                    order_records.append({
                        "order_id": f"order_{i}",
                        "symbol": "SHFE.cu2403" if i % 2 == 0 else "DCE.m2403",
                        "direction": "BUY" if i % 2 == 0 else "SELL",
                        "offset": "OPEN" if i % 2 == 0 else "CLOSE",
                        "limit_price": 68000.0 + i * 10,
                        "volume_orign": volume_orign,
                        "volume_left": volume_left,
                        "status": statuses[i % 3],
                        "insert_time": insert_time,
                        "exchange_order_id": f"exchange_{i}"
                    })
                if start_time:
                    start_dt = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
                    order_records = [o for o in order_records if datetime.strptime(o["insert_time"], "%Y-%m-%d %H:%M:%S") >= start_dt]
                if end_time:
                    end_dt = datetime.strptime(end_time, "%Y-%m-%d %H:%M:%S")
                    order_records = [o for o in order_records if datetime.strptime(o["insert_time"], "%Y-%m-%d %H:%M:%S") <= end_dt]
                if status:
                    if status == "ALIVE":
                        # 未成交和部分成交：status == "ALIVE"
                        order_records = [o for o in order_records if o["status"] == status]
                    elif status == "PARTIAL":
                        # 部分成交：status == "ALIVE" 且 0 < volume_left < volume_orign
                        order_records = [o for o in order_records if o["status"] == "ALIVE" and o["volume_left"] > 0 and o["volume_left"] < o["volume_orign"]]
                    elif status == "FINISHED":
                        # 全部成交：status == "FINISHED" 且 volume_left == 0
                        order_records = [o for o in order_records if o["status"] == status and o["volume_left"] == 0]
                    elif status == "CANCELLED":
                        # 已撤单：status == "FINISHED" 且 volume_left > 0
                        order_records = [o for o in order_records if o["status"] == "FINISHED" and o["volume_left"] > 0]
                return ApiResponse(code=0, msg="success", data={"orders": order_records, "total": len(order_records)})

            logger.error("执行器未连接")
            return ApiResponse(code=1006, msg="交易执行器未连接", data=None)
        
        # 设置用户ID
        executor.user_id = user.id
        
        # 从TQSDK获取委托单记录
        orders = executor.get_orders()

        order_list = []
        if isinstance(orders, dict):
            for v in orders.values():
                if isinstance(v, list):
                    order_list.extend(v)
                else:
                    order_list.append(v)
        elif isinstance(orders, list):
            order_list = orders
        else:
            order_list = []
        
        # 简化处理逻辑，直接返回所有订单
        order_records = []
        for order in order_list:
            # 尝试获取订单属性，处理不同格式的订单对象（支持字典和对象）
            if isinstance(order, dict):
                # 处理字典格式的订单数据
                order_id = order.get("order_id", order.get("id", ""))
                order_symbol = order.get("symbol", order.get("instrument_id", ""))
                direction = order.get("direction", "")
                offset = order.get("offset", "")
                limit_price = float(order.get("limit_price", order.get("price", 0.0)) or 0.0)
                volume_orign = float(order.get("volume_orign", order.get("volume", 0)) or 0)
                volume_left = float(order.get("volume_left", order.get("volume", 0)) or 0)
                order_status = _normalize_status(order.get("status", ""))
                
                # 尝试获取订单时间
                insert_time = order.get("insert_time", None)
                if not insert_time:
                    insert_time = order.get("datetime", None)
                if not insert_time:
                    insert_time = order.get("create_time", None)
                
                exchange_order_id = order.get("exchange_order_id", order.get("exchange_id", ""))
            else:
                # 处理对象格式的订单数据
                order_id = getattr(order, "order_id", getattr(order, "id", ""))
                order_symbol = getattr(order, "symbol", getattr(order, "instrument_id", ""))
                direction = getattr(order, "direction", "")
                offset = getattr(order, "offset", "")
                limit_price = float(getattr(order, "limit_price", getattr(order, "price", 0.0)) or 0.0)
                volume_orign = float(getattr(order, "volume_orign", getattr(order, "volume", 0)) or 0)
                volume_left = float(getattr(order, "volume_left", getattr(order, "volume", 0)) or 0)
                order_status = _normalize_status(getattr(order, "status", ""))
                
                # 尝试获取订单时间
                insert_time = getattr(order, "insert_time", None)
                if not insert_time:
                    insert_time = getattr(order, "datetime", None)
                if not insert_time:
                    insert_time = getattr(order, "create_time", None)
                
                exchange_order_id = getattr(order, "exchange_order_id", getattr(order, "exchange_id", ""))
            
            # 检查订单是否过期（超过当日的未成交订单视为过期）
            beijing_timezone = ZoneInfo("Asia/Shanghai")
            today_start = datetime.now(beijing_timezone).replace(hour=0, minute=0, second=0, microsecond=0)
            
            try:
                # 处理时区，确保订单时间是带时区的
                order_time = _parse_dt(insert_time)
                if order_time.tzinfo is None:
                    # 假设订单时间是北京时区的本地时间
                    order_time = order_time.replace(tzinfo=beijing_timezone)
                else:
                    # 如果已经带有时区，转换为北京时区
                    order_time = order_time.astimezone(beijing_timezone)
                
                # 检查订单是否在今天之前创建且状态为ALIVE
                is_expired = order_time < today_start and order_status == "ALIVE"
            except Exception as e:
                # 异常情况下，使用更简单的判断逻辑
                # 直接比较日期部分（忽略时区）
                order_date = _parse_dt(insert_time).date()
                today_date = today_start.date()
                is_expired = order_date < today_date and order_status == "ALIVE"
            
            # 构建订单记录
            order_records.append({
                "order_id": order_id,
                "symbol": order_symbol,
                "direction": direction,
                "offset": offset,
                "limit_price": limit_price,
                "volume_orign": volume_orign,
                "volume_left": volume_left,
                "status": order_status,
                "insert_time": _parse_dt(insert_time).strftime("%Y-%m-%d %H:%M:%S"),
                "exchange_order_id": exchange_order_id,
                "is_expired": is_expired
            })
        
        # 按时间排序
        order_records.sort(key=lambda x: x["insert_time"], reverse=True)
        
        logger.debug(f"Returning {len(order_records)} orders for user {user.id}")
        
        return ApiResponse(
            code=0,
            msg="success",
            data={
                "orders": order_records,
                "total": len(order_records)
            }
        )
    except Exception as e:
        logger.error(f"获取委托单记录失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return ApiResponse(code=500, msg=f"获取委托单记录失败: {str(e)}", data=None)


@router.post("", response_model=ApiResponse)
async def create_order(
    req: FutureOrderCreateRequest = Body(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        if not EXECUTOR_AVAILABLE or get_executor is None:
            return ApiResponse(code=1005, msg="系统错误，交易执行器不可用", data=None)

        executor = get_executor()
        if not executor or not executor.connected:
            return ApiResponse(code=1006, msg="交易执行器未连接", data=None)

        executor.user_id = user.id
        order = executor.place_order(
            symbol=req.symbol,
            direction=req.direction,
            offset=req.offset,
            volume=req.volume,
            price=req.limit_price,
            timeout=settings.order_timeout_seconds,
        )
        if not order:
            return ApiResponse(code=1007, msg="下单失败", data=None)

        try:
            executor.sync_to_db(db)
        except Exception:
            pass

        return ApiResponse(
            code=0,
            msg="success",
            data={
                "order_id": getattr(order, "order_id", ""),
                "symbol": getattr(order, "symbol", req.symbol),
                "status": getattr(order, "status", ""),
                "volume_orign": float(getattr(order, "volume_orign", req.volume) or req.volume),
                "volume_left": float(getattr(order, "volume_left", req.volume) or req.volume),
                "limit_price": float(getattr(order, "limit_price", req.limit_price or 0.0) or 0.0),
                "last_msg": getattr(order, "last_msg", ""),
            },
        )
    except Exception as e:
        logger.error(f"下单失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return ApiResponse(code=500, msg=f"下单失败: {str(e)}", data=None)
