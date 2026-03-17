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
        # 检查系统状态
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