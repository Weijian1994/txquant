from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timedelta
import logging

from app.db import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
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
            if s == "CANCELLED":
                return "CANCELED"
            return s

        # 检查执行器是否可用
        if not EXECUTOR_AVAILABLE or get_executor is None:
            if settings.debug_mock_tq_records and settings.app_env != "prod":
                logger.warning("执行器模块不可用，已启用 mock 委托单记录返回（dev/test）")
                order_records = []
                statuses = ["FINISHED", "CANCELED", "ALIVE"]
                for i in range(10):
                    insert_time = (datetime.now() - timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
                    order_records.append({
                        "order_id": f"order_{i}",
                        "symbol": "SHFE.cu2403" if i % 2 == 0 else "DCE.m2403",
                        "direction": "BUY" if i % 2 == 0 else "SELL",
                        "offset": "OPEN" if i % 2 == 0 else "CLOSE",
                        "limit_price": 68000.0 + i * 10,
                        "volume_orign": 1.0,
                        "volume_left": 0.0 if i % 2 == 0 else 1.0,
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
                    order_records = [o for o in order_records if o["status"] == status]
                return ApiResponse(code=0, msg="success", data={"orders": order_records, "total": len(order_records)})

            logger.error("执行器模块不可用或未初始化")
            return ApiResponse(code=1005, msg="系统错误，交易执行器不可用", data=None)
        
        # 获取执行器
        executor = get_executor()
        if not executor or not executor.connected:
            if settings.debug_mock_tq_records and settings.app_env != "prod":
                logger.warning("执行器未连接，已启用 mock 委托单记录返回（dev/test）")
                order_records = []
                statuses = ["FINISHED", "CANCELED", "ALIVE"]
                for i in range(10):
                    insert_time = (datetime.now() - timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
                    order_records.append({
                        "order_id": f"order_{i}",
                        "symbol": "SHFE.cu2403" if i % 2 == 0 else "DCE.m2403",
                        "direction": "BUY" if i % 2 == 0 else "SELL",
                        "offset": "OPEN" if i % 2 == 0 else "CLOSE",
                        "limit_price": 68000.0 + i * 10,
                        "volume_orign": 1.0,
                        "volume_left": 0.0 if i % 2 == 0 else 1.0,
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
                    order_records = [o for o in order_records if o["status"] == status]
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
        
        # 处理筛选逻辑
        filtered_orders = []
        for o in order_list:
            o_symbol = _normalize_symbol(getattr(o, "symbol", None))
            if symbol and _normalize_symbol(symbol) != o_symbol:
                continue
            filtered_orders.append(o)
        
        # 时间筛选
        if start_time:
            start_dt = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
            filtered_orders = [o for o in filtered_orders if _parse_dt(getattr(o, "insert_time", None)) >= start_dt]
        if end_time:
            end_dt = datetime.strptime(end_time, "%Y-%m-%d %H:%M:%S")
            filtered_orders = [o for o in filtered_orders if _parse_dt(getattr(o, "insert_time", None)) <= end_dt]
        
        # 状态筛选
        if status:
            filtered_orders = [o for o in filtered_orders if _normalize_status(getattr(o, "status", None)) == status]
        
        # 按时间排序
        filtered_orders.sort(key=lambda x: _parse_dt(getattr(x, "insert_time", None)), reverse=True)
        
        # 构建响应数据
        order_records = []
        for order in filtered_orders:
            order_records.append({
                "order_id": getattr(order, "order_id", ""),
                "symbol": getattr(order, "symbol", ""),
                "direction": getattr(order, "direction", ""),
                "offset": getattr(order, "offset", ""),
                "limit_price": float(getattr(order, "limit_price", 0.0) or 0.0),
                "volume_orign": float(getattr(order, "volume_orign", 0) or 0),
                "volume_left": float(getattr(order, "volume_left", 0) or 0),
                "status": _normalize_status(getattr(order, "status", "")),
                "insert_time": _parse_dt(getattr(order, "insert_time", None)).strftime("%Y-%m-%d %H:%M:%S"),
                "exchange_order_id": getattr(order, "exchange_order_id", "")
            })
        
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
