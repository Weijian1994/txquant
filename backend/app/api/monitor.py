"""
监控API模块
"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from typing import Dict, List

from app.db import get_db
from app.models.user import User
from app.core.deps import get_current_user
from app.core.monitor import monitor
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/monitor", tags=["monitor"])

@router.get("/metrics", response_model=ApiResponse)
async def get_monitoring_metrics(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """获取监控指标"""
    try:
        metrics = monitor.get_metrics()
        return ApiResponse(
            code=0,
            msg="success",
            data=metrics
        )
    except Exception as e:
        return ApiResponse(
            code=1005,
            msg=f"获取监控指标失败: {str(e)}",
            data=None
        )

@router.get("/alerts", response_model=ApiResponse)
async def get_alerts(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """获取告警列表"""
    try:
        alerts = monitor.get_alerts()
        return ApiResponse(
            code=0,
            msg="success",
            data=alerts
        )
    except Exception as e:
        return ApiResponse(
            code=1005,
            msg=f"获取告警列表失败: {str(e)}",
            data=None
        )

@router.post("/alerts/{alert_id}/resolve", response_model=ApiResponse)
async def resolve_alert(
    alert_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """解决告警"""
    try:
        monitor.resolve_alert(alert_id)
        return ApiResponse(
            code=0,
            msg="success",
            data=None
        )
    except Exception as e:
        return ApiResponse(
            code=1005,
            msg=f"解决告警失败: {str(e)}",
            data=None
        )

@router.get("/health", response_model=ApiResponse)
async def health_check():
    """健康检查"""
    try:
        system_metrics = monitor.get_metrics().get("system", {})
        return ApiResponse(
            code=0,
            msg="success",
            data={
                "status": "healthy",
                "system": system_metrics,
                "timestamp": system_metrics.get("timestamp", None)
            }
        )
    except Exception as e:
        return ApiResponse(
            code=1005,
            msg=f"健康检查失败: {str(e)}",
            data={"status": "unhealthy"}
        )


@router.get("/price-service", response_model=ApiResponse)
async def get_price_service_status(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """获取价格服务状态"""
    try:
        from app.services.price_service_v2 import get_price_service_v2
        from app.core.cache import cache
        
        ps = get_price_service_v2()
        
        return ApiResponse(
            code=0,
            msg="success",
            data={
                "is_running": ps.is_running,
                "subscribed_symbols": list(ps.subscribed_symbols),
                "subscribed_count": len(ps.subscribed_symbols),
                "price_cache_size": len(ps.price_cache),
                "redis_connected": cache.redis is not None
            }
        )
    except Exception as e:
        return ApiResponse(
            code=1005,
            msg=f"获取价格服务状态失败: {str(e)}",
            data=None
        )

@router.get("/tqsdk", response_model=ApiResponse)
async def get_tqsdk_status(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        from app.config import settings
        from app.core.cache import cache
        from app.core.runtime_settings import snapshot as runtime_snapshot
        from app.services.price_service_v2 import get_price_service_v2
        import socket
        import time

        tqsdk_status = None
        try:
            tqsdk_status = cache.get("service:status:tqsdk")
            if isinstance(tqsdk_status, (bytes, bytearray)):
                tqsdk_status = tqsdk_status.decode("utf-8", errors="ignore")
        except Exception:
            tqsdk_status = None

        executor_data = None
        try:
            from executor.future_executor import get_executor

            ex = get_executor()
            executor_data = {
                "connected": bool(getattr(ex, "connected", False)),
                "is_sim": bool(getattr(ex, "is_sim", True)),
                "healthy": bool(ex.is_healthy()) if hasattr(ex, "is_healthy") else None,
                "last_update_at": float(getattr(ex, "_last_update_at", 0.0) or 0.0),
            }
        except Exception:
            executor_data = None

        ps = get_price_service_v2()

        def _tcp_check(host: str, port: int, timeout: float = 2.0):
            started = time.time()
            try:
                sock = socket.create_connection((host, port), timeout=timeout)
                sock.close()
                return {"ok": True, "cost_ms": int((time.time() - started) * 1000)}
            except Exception as e:
                return {"ok": False, "cost_ms": int((time.time() - started) * 1000), "error": str(e)[:120]}

        td_url_override = str(getattr(settings, "tqsdk_td_url_override", "") or "").strip() or None
        td_url = None
        broker_id = str(getattr(settings, "tq_future_company", "") or "").strip()
        cfg_fetch = None
        try:
            import json
            from urllib.parse import quote
            from urllib.request import urlopen, Request

            cfg_url = f"https://files.shinnytech.com/{quote(broker_id)}.json" if broker_id else None
            if cfg_url:
                with urlopen(Request(cfg_url, headers={"User-Agent": "curl/8"}), timeout=5) as r:
                    broker_list = json.loads(r.read())
                td_url = (broker_list.get(broker_id) or {}).get("url")
                cfg_fetch = {"ok": True, "url": cfg_url}
        except Exception as e:
            cfg_fetch = {"ok": False, "error": str(e)[:120]}

        trade_ws = None
        effective_td_url = td_url_override or td_url
        if isinstance(effective_td_url, str) and "://" in effective_td_url:
            hp = effective_td_url.split("://", 1)[1].split("/", 1)[0]
            host = hp.split(":", 1)[0]
            port = int(hp.split(":", 1)[1]) if ":" in hp else 443
            trade_ws = _tcp_check(host, port)
            trade_ws["td_url"] = effective_td_url

        net = {
            "market_https": _tcp_check("free-api.shinnytech.com", 443),
            "broker_id": broker_id,
            "broker_cfg": cfg_fetch,
            "td_url_from_cfg": td_url,
            "td_url_override": td_url_override,
            "td_url_effective": effective_td_url,
            "trade_ws": trade_ws,
        }

        return ApiResponse(
            code=0,
            msg="success",
            data={
                "tqsdk_status": tqsdk_status,
                "network": net,
                "settings": {
                    "trading_enabled": bool(runtime_snapshot().get("trading_enabled", getattr(settings, "trading_enabled", False))),
                    "auto_start_trading_engine": bool(getattr(settings, "auto_start_trading_engine", False)),
                    "price_service_mode": str(runtime_snapshot().get("price_service_mode", getattr(settings, "price_service_mode", "auto")) or "auto"),
                    "disable_proxy_for_tqsdk": bool(getattr(settings, "disable_proxy_for_tqsdk", False)),
                    "tqsdk_connect_timeout_seconds": int(getattr(settings, "tqsdk_connect_timeout_seconds", 30) or 30),
                    "tqsdk_update_deadline_seconds": float(getattr(settings, "tqsdk_update_deadline_seconds", 0.5) or 0.5),
                },
                "runtime_settings": runtime_snapshot(),
                "price_service": {
                    "is_running": bool(getattr(ps, "is_running", False)),
                    "subscribed_count": len(getattr(ps, "subscribed_symbols", set()) or []),
                },
                "executor": executor_data,
            },
        )
    except Exception as e:
        return ApiResponse(
            code=1005,
            msg=f"获取 TQSDK 状态失败: {str(e)}",
            data=None,
        )


@router.get("/websocket", response_model=ApiResponse)
async def get_websocket_status(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """获取 WebSocket 连接状态"""
    try:
        from app.api.ws_v2 import MAX_CONNECTIONS_PER_USER
        from app.core.websocket_monitor import websocket_monitor
        
        # 使用 WebSocketMonitor 获取详细的监控数据
        stats = websocket_monitor.get_stats()
        
        return ApiResponse(
            code=0,
            msg="success",
            data={
                "total_connections": stats["connection_count"],
                "unique_users": stats["user_count"],
                "max_connections_per_user": MAX_CONNECTIONS_PER_USER,
                "user_connections": stats["user_connections"],
                "avg_message_time_ms": stats["avg_message_time_ms"],
                "resource_metrics": stats["resource_metrics"],
                "connection_history": stats["connection_history"]
            }
        )
    except Exception as e:
        return ApiResponse(
            code=1005,
            msg=f"获取 WebSocket 状态失败: {str(e)}",
            data=None
        )
