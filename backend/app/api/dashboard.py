import asyncio
import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict, Any

from app.db import get_db
from app.models.user import User
from app.core.deps import get_current_user
from app.core.cache import cache
from app.schemas.common import ApiResponse
from app.api.account import get_account_summary, get_future_account, get_stock_account
from app.api.strategies import get_strategies
from app.api.positions import get_positions

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

@router.get("", response_model=ApiResponse)
async def get_dashboard_data(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """
    聚合首页所需的所有数据：
    1. 账户概览 (summary)
    2. 期货账户配置 (future)
    3. 股票账户配置 (stock)
    4. 策略状态与配置 (strategies)
    5. 持仓明细 (positions)
    """
    # 优先从缓存获取，缓存时间设为 2 秒，既保证了实时性，又能在高并发/快速切换时显著减轻后端压力
    cache_key = f"dashboard:data:{user.id}"
    try:
        cached_data = cache.get(cache_key)
        if cached_data:
            return ApiResponse(code=0, msg="success", data=cached_data)
    except Exception as e:
        logging.getLogger(__name__).debug(f"Dashboard cache get error: {e}")

    try:
        # 使用 asyncio.gather 实现并行调用（虽然内部目前是同步 IO，但在 FastAPI/Uvicorn 环境下仍有一定调度优势）
        summary_task = get_account_summary(db, user)
        future_task = get_future_account(db, user)
        stock_task = get_stock_account(db, user)
        strategies_task = get_strategies(db, user.id)
        
        results = await asyncio.gather(
            summary_task,
            future_task,
            stock_task,
            strategies_task,
            return_exceptions=True
        )
        
        # 处理可能的异常
        for res in results:
            if isinstance(res, Exception):
                raise res
                
        summary_res, future_res, stock_res, strategies_res = results
        positions_res = get_positions(db, user)
        
        dashboard_data = {
            "summary": summary_res.data if hasattr(summary_res, 'data') else summary_res.get('data'),
            "future": future_res.data if hasattr(future_res, 'data') else future_res.get('data'),
            "stock": stock_res.data if hasattr(stock_res, 'data') else stock_res.get('data'),
            "strategies": strategies_res.data if hasattr(strategies_res, 'data') else strategies_res.get('data'),
            "positions": positions_res.data if hasattr(positions_res, 'data') else positions_res.get('data')
        }
        
        # 写入缓存
        try:
            cache.set(cache_key, dashboard_data, expire=2)
        except Exception as e:
            logging.getLogger(__name__).debug(f"Dashboard cache set error: {e}")
            
        return ApiResponse(code=0, msg="success", data=dashboard_data)
    except Exception as e:
        import traceback
        logger = logging.getLogger(__name__)
        logger.error(f"Dashboard data error: {e}")
        logger.error(traceback.format_exc())
        return ApiResponse(
            code=1005,
            msg=f"获取仪表盘数据失败: {str(e)}",
            data=None
        )
