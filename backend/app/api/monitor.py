from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
import psutil
import time

from app.db import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/api/monitor", tags=["monitor"])


@router.get("/status", response_model=ApiResponse)
async def get_system_status(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """获取系统状态
    
    Returns:
        ApiResponse: 包含系统状态信息的响应
    """
    # 获取CPU使用情况
    cpu_percent = psutil.cpu_percent(interval=1)
    cpu_count = psutil.cpu_count()
    
    # 获取内存使用情况
    memory = psutil.virtual_memory()
    memory_percent = memory.percent
    memory_used = memory.used / 1024 / 1024 / 1024  # 转换为GB
    memory_total = memory.total / 1024 / 1024 / 1024  # 转换为GB
    
    # 获取磁盘使用情况
    disk = psutil.disk_usage('/')
    disk_percent = disk.percent
    disk_used = disk.used / 1024 / 1024 / 1024  # 转换为GB
    disk_total = disk.total / 1024 / 1024 / 1024  # 转换为GB
    
    # 测试数据库连接
    db_status = "ok"
    try:
        # 执行一个简单的查询来测试数据库连接
        db.execute("SELECT 1")
    except Exception as e:
        db_status = f"error: {str(e)}"
    
    # 获取系统启动时间
    boot_time = psutil.boot_time()
    uptime = time.time() - boot_time
    
    # 构建响应数据
    data = {
        "cpu": {
            "percent": cpu_percent,
            "count": cpu_count
        },
        "memory": {
            "percent": memory_percent,
            "used_gb": round(memory_used, 2),
            "total_gb": round(memory_total, 2)
        },
        "disk": {
            "percent": disk_percent,
            "used_gb": round(disk_used, 2),
            "total_gb": round(disk_total, 2)
        },
        "database": db_status,
        "uptime": {
            "seconds": int(uptime),
            "formatted": f"{int(uptime // 3600)}h {int((uptime % 3600) // 60)}m {int(uptime % 60)}s"
        }
    }
    
    return ApiResponse(
        code=0,
        msg="success",
        data=data
    )


@router.get("/health", response_model=ApiResponse)
async def health_check():
    """健康检查端点
    
    Returns:
        ApiResponse: 健康检查响应
    """
    return ApiResponse(
        code=0,
        msg="ok",
        data={"status": "healthy"}
    )
