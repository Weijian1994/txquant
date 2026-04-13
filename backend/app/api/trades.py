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

            logger.error("执行器模块不可用或未初始化")
            return ApiResponse(code=1005, msg="系统错误，交易执行器不可用", data=None)
        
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

            logger.error("执行器未连接")
            return ApiResponse(code=1006, msg="交易执行器未连接", data=None)
        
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
        
        # 处理筛选逻辑
        filtered_trades = []
        for t in trade_list:
            t_symbol = _normalize_symbol(getattr(t, "symbol", None))
            if symbol and _normalize_symbol(symbol) != t_symbol:
                continue
            filtered_trades.append(t)
        
        # 时间筛选
        if start_time:
            start_dt = datetime.strptime(start_time, "%Y-%m-%d %H:%M:%S")
            filtered_trades = [t for t in filtered_trades if _parse_dt(getattr(t, "trade_time", None)) >= start_dt]
        if end_time:
            end_dt = datetime.strptime(end_time, "%Y-%m-%d %H:%M:%S")
            filtered_trades = [t for t in filtered_trades if _parse_dt(getattr(t, "trade_time", None)) <= end_dt]
        
        # 按时间排序
        filtered_trades.sort(key=lambda x: _parse_dt(getattr(x, "trade_time", None)), reverse=True)
        
        # 构建响应数据
        trade_records = []
        for trade in filtered_trades:
            trade_records.append({
                "trade_id": getattr(trade, "trade_id", ""),
                "symbol": getattr(trade, "symbol", ""),
                "direction": getattr(trade, "direction", ""),
                "offset": getattr(trade, "offset", ""),
                "price": float(getattr(trade, "price", 0.0) or 0.0),
                "volume": float(getattr(trade, "volume", 0) or 0),
                "trade_time": _parse_dt(getattr(trade, "trade_time", None)).strftime("%Y-%m-%d %H:%M:%S"),
                "fee": float(getattr(trade, "fee", 0.0) or 0.0),
                "order_id": getattr(trade, "order_id", "")
            })
        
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
