import os
import threading
from datetime import datetime, timezone
import logging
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

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/backtest", tags=["backtest"])


def run_backtest_async(task_id: int):
    """异步运行回测"""
    from app.db import SessionLocal
    from app.models.account import FutureAccount
    db = SessionLocal()
    
    try:
        task = db.query(BacktestTask).filter(BacktestTask.id == task_id).first()
        if not task:
            return
        
        task.status = BacktestStatus.running
        db.commit()
        
        # 获取用户绑定的期货账号和密码
        from app.core.encrypt import decrypt_account_password
        future_account = db.query(FutureAccount).filter(FutureAccount.user_id == task.user_id).first()
        account_id = ""
        password = ""
        if future_account:
            # 绑定了账户，使用实盘账号
            account_id = future_account.account_id
            password = decrypt_account_password(future_account.password_encrypted)
        else:
            # 未绑定账户，使用配置文件中的期货模拟账号和密码
            from app.config import settings
            account_id = settings.future_sim_account_id
            password = settings.future_sim_password
        
        engine = get_backtest_engine()
        result = engine.run_backtest(
            symbols=task.symbols,
            start_date=task.start_date.strftime("%Y-%m-%d"),
            end_date=task.end_date.strftime("%Y-%m-%d"),
            initial_capital=task.initial_capital,
            account_id=account_id,
            password=password
        )
        
        task.status = BacktestStatus.completed
        task.result_file = result['csv_file']
        task.stats = result['stats']
        task.completed_at = datetime.now(timezone.utc)
        db.commit()
        
    except Exception as e:
        logger.error(f"回测失败: {e}")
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
    logger.debug(f"Creating backtest task for user {user.id}")
    if not verify_password(body.password, user.password_hash):
        logger.warning(f"Password verification failed for user {user.id}")
        return ApiResponse(code=1003, msg="密码错误", data=None)
    
    try:
        start_date = datetime.strptime(body.start_date, "%Y-%m-%d").date()
        end_date = datetime.strptime(body.end_date, "%Y-%m-%d").date()
    except ValueError as e:
        logger.warning(f"Invalid date format: {e}")
        return ApiResponse(code=1004, msg="日期格式错误", data=None)
    
    task = BacktestTask(
        user_id=user.id,
        symbols=body.symbols,
        start_date=start_date,
        end_date=end_date,
        initial_capital=body.initial_capital,
        status=BacktestStatus.pending,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    
    logger.debug(f"Backtest task created: {task.id}, symbols: {body.symbols}, start_date: {start_date}, end_date: {end_date}, initial_capital: {body.initial_capital}")
    
    is_testing = (getattr(settings, "app_env", "dev") == "test") or ("PYTEST_CURRENT_TEST" in os.environ)
    if is_testing:
        run_backtest_async(task.id)
    else:
        thread = threading.Thread(target=run_backtest_async, args=(task.id,), daemon=True)
        thread.start()
    
    logger.debug(f"Backtest task {task.id} started in background thread")
    return ApiResponse(code=0, msg="success", data={"task_id": task.id})


@router.get("/{task_id}", response_model=ApiResponse)
def get_backtest(
    task_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Getting backtest result for task {task_id} and user {user.id}")
    task = db.query(BacktestTask).filter(BacktestTask.id == task_id, BacktestTask.user_id == user.id).first()
    if not task:
        logger.warning(f"Backtest task {task_id} not found for user {user.id}")
        return ApiResponse(code=1004, msg="资源不存在", data=None)
    
    logger.debug(f"Returning backtest result for task {task_id}, status: {task.status.value}")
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
    logger.debug(f"Downloading backtest result for task {task_id} and user {user.id}")
    task = db.query(BacktestTask).filter(BacktestTask.id == task_id, BacktestTask.user_id == user.id).first()
    if not task or not task.result_file:
        logger.warning(f"Backtest task {task_id} not found or no result file for user {user.id}")
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="资源不存在或暂无结果文件")
    
    path = task.result_file
    if not os.path.isabs(path):
        path = os.path.join(settings.upload_dir, os.path.basename(path))
    
    if not os.path.isfile(path):
        logger.warning(f"Backtest result file not found: {path}")
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="文件不存在")
    
    logger.debug(f"Downloading backtest result file: {path}")
    return FileResponse(path, filename=os.path.basename(path), media_type="text/csv")
