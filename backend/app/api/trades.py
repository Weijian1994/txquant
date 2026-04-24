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

router = APIRouter(prefix="/trades", tags=["trades"])

# 延迟导入executor，避免循环导入
try:
    from executor.future_executor import get_executor
    EXECUTOR_AVAILABLE = True
except ImportError as e:
    get_executor = None
    EXECUTOR_AVAILABLE = False
    logger.warning(f"Executor模块不可用，成交记录功能将被禁用: {e}")


@router.get("", response_model=ApiResponse)
async def get_trades(
    start_time: Optional[str] = Query(None, description="开始时间，格式：YYYY-MM-DD HH:MM:SS"),
    end_time: Optional[str] = Query(None, description="结束时间，格式：YYYY-MM-DD HH:MM:SS"),
    symbol: Optional[str] = Query(None, description="合约代码"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """获取成交记录
    
    - **start_time**: 开始时间，格式：YYYY-MM-DD HH:MM:SS
    - **end_time**: 结束时间，格式：YYYY-MM-DD HH:MM:SS
    - **symbol**: 合约代码，为空则查询所有合约
    
    返回从TQSDK获取的成交记录列表，包含成交时间、合约、方向、开平、价格、数量、手续费等信息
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

        # 检查执行器是否可用
        if not EXECUTOR_AVAILABLE or get_executor is None:
            if settings.debug_mock_tq_records and settings.app_env != "prod":
                logger.warning("执行器模块不可用，已启用 mock 成交记录返回（dev/test）")
                trade_records = []
                for i in range(10):
                    trade_time = (datetime.now() - timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
                    trade_records.append({
                        "trade_id": f"trade_{i}",
                        "symbol": "SHFE.cu2403" if i % 2 == 0 else "DCE.m2403",
                        "direction": "BUY" if i % 2 == 0 else "SELL",
                        "offset": "OPEN" if i % 2 == 0 else "CLOSE",
                        "price": 68000.0 + i * 10,
                        "volume": 1.0,
                        "trade_time": trade_time,
                        "fee": 12.5,
                        "order_id": f"order_{i}"
                    })
                if start_time:
                    start_dt = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
                    trade_records = [t for t in trade_records if datetime.strptime(t["trade_time"], "%Y-%m-%d %H:%M:%S") >= start_dt]
                if end_time:
                    end_dt = datetime.strptime(end_time, "%Y-%m-%d %H:%M:%S")
                    trade_records = [t for t in trade_records if datetime.strptime(t["trade_time"], "%Y-%m-%d %H:%M:%S") <= end_dt]
                return ApiResponse(code=0, msg="success", data={"trades": trade_records, "total": len(trade_records)})

            # 执行器不可用时，从数据库获取成交记录
            logger.warning("执行器模块不可用，从数据库获取成交记录")
            from app.models.order import Order, OrderStatus
            
            # 构建查询
            query = db.query(Order).filter(
                Order.user_id == user.id,
                Order.status == OrderStatus.filled
            )
            
            # 时间范围筛选
            if start_time:
                start_dt = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
                query = query.filter(Order.created_at >= start_dt)
            if end_time:
                end_dt = datetime.strptime(end_time, "%Y-%m-%d %H:%M:%S")
                query = query.filter(Order.created_at <= end_dt)
            if symbol:
                query = query.filter(Order.symbol == symbol)
            
            # 获取成交记录
            orders = query.order_by(Order.created_at.desc()).all()
            
            # 构建成交记录列表
            trade_records = []
            for order in orders:
                trade_records.append({
                    "trade_id": f"db_trade_{order.id}",
                    "symbol": order.symbol,
                    "direction": order.direction,
                    "offset": "OPEN",  # 数据库中可能没有offset字段，默认设为OPEN
                    "price": order.price,
                    "volume": order.volume,
                    "trade_time": order.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                    "fee": order.fee or 0,
                    "order_id": order.order_id
                })
            
            return ApiResponse(
                code=0,
                msg="success",
                data={
                    "trades": trade_records,
                    "total": len(trade_records)
                }
            )
        
        # 获取执行器
        executor = get_executor()
        if not executor or not executor.connected:
            if settings.debug_mock_tq_records and settings.app_env != "prod":
                logger.warning("执行器未连接，已启用 mock 成交记录返回（dev/test）")
                trade_records = []
                for i in range(10):
                    trade_time = (datetime.now() - timedelta(minutes=i)).strftime("%Y-%m-%d %H:%M:%S")
                    trade_records.append({
                        "trade_id": f"trade_{i}",
                        "symbol": "SHFE.cu2403" if i % 2 == 0 else "DCE.m2403",
                        "direction": "BUY" if i % 2 == 0 else "SELL",
                        "offset": "OPEN" if i % 2 == 0 else "CLOSE",
                        "price": 68000.0 + i * 10,
                        "volume": 1.0,
                        "trade_time": trade_time,
                        "fee": 12.5,
                        "order_id": f"order_{i}"
                    })
                return ApiResponse(code=0, msg="success", data={"trades": trade_records, "total": len(trade_records)})

            # 执行器未连接时，从数据库获取成交记录
            logger.warning("执行器未连接，从数据库获取成交记录")
            from app.models.order import Order, OrderStatus
            
            # 构建查询
            query = db.query(Order).filter(
                Order.user_id == user.id,
                Order.status == OrderStatus.filled
            )
            
            # 时间范围筛选
            if start_time:
                start_dt = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
                query = query.filter(Order.created_at >= start_dt)
            if end_time:
                end_dt = datetime.strptime(end_time, "%Y-%m-%d %H:%M:%S")
                query = query.filter(Order.created_at <= end_dt)
            if symbol:
                query = query.filter(Order.symbol == symbol)
            
            # 获取成交记录
            orders = query.order_by(Order.created_at.desc()).all()
            
            # 构建成交记录列表
            trade_records = []
            for order in orders:
                trade_records.append({
                    "trade_id": f"db_trade_{order.id}",
                    "symbol": order.symbol,
                    "direction": order.direction,
                    "offset": "OPEN",  # 数据库中可能没有offset字段，默认设为OPEN
                    "price": order.price,
                    "volume": order.volume,
                    "trade_time": order.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                    "fee": order.fee or 0,
                    "order_id": order.order_id
                })
            
            return ApiResponse(
                code=0,
                msg="success",
                data={
                    "trades": trade_records,
                    "total": len(trade_records)
                }
            )
        
        # 设置用户ID
        executor.user_id = user.id
        
        # 从TQSDK获取成交记录
        trades = executor.get_trades()

        trade_list = []
        if isinstance(trades, dict):
            for v in trades.values():
                if isinstance(v, list):
                    trade_list.extend(v)
                else:
                    trade_list.append(v)
        elif isinstance(trades, list):
            trade_list = trades
        else:
            trade_list = []
        
        # 简化处理逻辑，直接返回所有成交
        trade_records = []
        for trade in trade_list:
            # 尝试获取成交属性，处理不同格式的成交对象（支持字典和对象）
            if isinstance(trade, dict):
                # 处理字典格式的成交数据
                trade_id = trade.get("trade_id", trade.get("id", ""))
                trade_symbol = trade.get("symbol", trade.get("instrument_id", ""))
                direction = trade.get("direction", "")
                offset = trade.get("offset", "")
                price = float(trade.get("price", 0.0) or 0.0)
                volume = float(trade.get("volume", 0) or 0)
                
                # 尝试获取成交时间
                trade_time = trade.get("trade_time", None)
                if not trade_time:
                    trade_time = trade.get("datetime", None)
                if not trade_time:
                    trade_time = trade.get("create_time", None)
                
                fee = float(trade.get("fee", 0.0) or 0.0)
                order_id = trade.get("order_id", "")
            else:
                # 处理对象格式的成交数据
                trade_id = getattr(trade, "trade_id", getattr(trade, "id", ""))
                trade_symbol = getattr(trade, "symbol", getattr(trade, "instrument_id", ""))
                direction = getattr(trade, "direction", "")
                offset = getattr(trade, "offset", "")
                price = float(getattr(trade, "price", 0.0) or 0.0)
                volume = float(getattr(trade, "volume", 0) or 0)
                
                # 尝试获取成交时间
                trade_time = getattr(trade, "trade_time", None)
                if not trade_time:
                    trade_time = getattr(trade, "datetime", None)
                if not trade_time:
                    trade_time = getattr(trade, "create_time", None)
                
                fee = float(getattr(trade, "fee", 0.0) or 0.0)
                order_id = getattr(trade, "order_id", "")
            
            # 构建成交记录
            trade_records.append({
                "trade_id": trade_id,
                "symbol": trade_symbol,
                "direction": direction,
                "offset": offset,
                "price": price,
                "volume": volume,
                "trade_time": _parse_dt(trade_time).strftime("%Y-%m-%d %H:%M:%S"),
                "fee": fee,
                "order_id": order_id
            })
        
        # 按时间排序
        trade_records.sort(key=lambda x: x["trade_time"], reverse=True)
        
        logger.debug(f"Returning {len(trade_records)} trades for user {user.id}")
        
        return ApiResponse(
            code=0,
            msg="success",
            data={
                "trades": trade_records,
                "total": len(trade_records)
            }
        )
    except Exception as e:
        logger.error(f"获取成交记录失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return ApiResponse(code=500, msg=f"获取成交记录失败: {str(e)}", data=None)
