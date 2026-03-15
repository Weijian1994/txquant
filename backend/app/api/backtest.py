import os
import threading
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User
from app.models.backtest import BacktestTask, BacktestStatus
from app.schemas.common import ApiResponse
from app.schemas.backtest import BacktestPostRequest
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.config import settings
from engine.backtest_engine import get_backtest_engine

router = APIRouter(prefix="/backtest", tags=["backtest"])


def run_backtest_async(task_id: int):
    """异步运行回测"""
    from app.db import SessionLocal
    db = SessionLocal()
    
    try:
        task = db.query(BacktestTask).filter(BacktestTask.id == task_id).first()
        if not task:
            return
        
        task.status = BacktestStatus.running
        db.commit()
        
        engine = get_backtest_engine()
        result = engine.run_backtest(
            symbols=task.symbols,
            start_date=task.start_date.strftime("%Y-%m-%d"),
            end_date=task.end_date.strftime("%Y-%m-%d"),
            initial_capital=task.initial_capital
        )
        
        task.status = BacktestStatus.completed
        task.result_file = result['csv_file']
        task.stats = result['stats']
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
        
    except Exception as e:
        print(f"回测失败: {e}")
        task.status = BacktestStatus.failed
        db.commit()
    finally:
        db.close()


@router.post("", response_model=ApiResponse)
def post_backtest(
    body: BacktestPostRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(body.password, user.password_hash):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    task = BacktestTask(
        user_id=user.id,
        symbols=body.symbols,
        start_date=datetime.strptime(body.start_date, "%Y-%m-%d").date(),
        end_date=datetime.strptime(body.end_date, "%Y-%m-%d").date(),
        initial_capital=body.initial_capital,
        status=BacktestStatus.pending,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    
    thread = threading.Thread(target=run_backtest_async, args=(task.id,))
    thread.start()
    
    return ApiResponse(code=0, msg="success", data={"task_id": task.id})


@router.get("/{task_id}", response_model=ApiResponse)
def get_backtest(
    task_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = db.query(BacktestTask).filter(BacktestTask.id == task_id, BacktestTask.user_id == user.id).first()
    if not task:
        return ApiResponse(code=1004, msg="资源不存在", data=None)
    return ApiResponse(
        code=0,
        msg="success",
        data={
            "status": task.status.value,
            "result_file": task.result_file,
            "stats": task.stats,
            "download_url": f"/api/backtest/{task_id}/download" if task.result_file else None,
        },
    )


@router.get("/{task_id}/download")
def download_backtest_result(
    task_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = db.query(BacktestTask).filter(BacktestTask.id == task_id, BacktestTask.user_id == user.id).first()
    if not task or not task.result_file:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="资源不存在或暂无结果文件")
    path = task.result_file
    if not os.path.isabs(path):
        path = os.path.join(settings.upload_dir, os.path.basename(path))
    if not os.path.isfile(path):
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(path, filename=os.path.basename(path), media_type="text/csv")
