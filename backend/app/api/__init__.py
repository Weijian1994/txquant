from fastapi import APIRouter
from app.api import (
    account,
    auth,
    backtest,
    dashboard,
    engine_control,
    monitor,
    orders,
    positions,
    push_simple,
    strategies,
    trading_record,
    user,
    ws_v2,
    trades,
    orders_v2
)

api_router = APIRouter()

api_router.include_router(account.router)
api_router.include_router(auth.router)
api_router.include_router(backtest.router)
api_router.include_router(dashboard.router)
api_router.include_router(engine_control.router)
api_router.include_router(engine_control.router_control)
api_router.include_router(monitor.router)
api_router.include_router(orders.router)
api_router.include_router(positions.router)
api_router.include_router(push_simple.router)
api_router.include_router(strategies.router)
api_router.include_router(trading_record.router)
api_router.include_router(user.router)
api_router.include_router(ws_v2.router)
api_router.include_router(trades.router)
api_router.include_router(orders_v2.router)