"""
定时任务调度器
用于执行定时备份、日志清理等任务
"""
import os
import sys
import logging
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler()


def daily_backup():
    """每日备份任务"""
    try:
        from scripts.db_backup import create_backup
        result = create_backup(note="daily auto backup")
        if result.get("success"):
            logger.info(f"Daily backup completed: {result['backup']['filename']}")
        else:
            logger.error(f"Daily backup failed: {result.get('error')}")
    except Exception as e:
        logger.error(f"Daily backup exception: {e}")


def cleanup_old_logs():
    """清理过期日志"""
    try:
        from app.core.compliance_logging import ComplianceLogHandler
        log_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
        
        from app.config import settings
        cutoff_date = datetime.now() - timedelta(days=settings.log_retention_days)
        cleaned = 0
        
        for log_file in os.listdir(log_dir):
            if log_file.endswith('.log') and '.' in log_file:
                try:
                    date_str = log_file.split('.')[-1]
                    file_date = datetime.strptime(date_str, "%Y-%m-%d")
                    if file_date < cutoff_date:
                        file_path = os.path.join(log_dir, log_file)
                        hash_file = file_path + ".sha256"
                        os.remove(file_path)
                        if os.path.exists(hash_file):
                            os.remove(hash_file)
                        cleaned += 1
                except (ValueError, OSError):
                    pass
        
        if cleaned > 0:
            logger.info(f"Cleaned old log files: {cleaned}")
    except Exception as e:
        logger.error(f"Cleanup old logs exception: {e}")


def verify_backup_integrity():
    """验证备份完整性"""
    try:
        from scripts.db_backup import list_backups, verify_backup
        
        backups = list_backups()
        latest = backups.get("backups", [])[0] if backups.get("backups") else None
        
        if latest:
            result = verify_backup(latest["filename"])
            if result.get("hash_valid") and result.get("db_integrity"):
                logger.info(f"Backup verified: {latest['filename']}")
            else:
                logger.warning(f"Backup verification failed: {latest['filename']}, result: {result}")
    except Exception as e:
        logger.error(f"Backup verification exception: {e}")


def check_timeout_orders():
    """检查超时订单并自动撤单
    
    使用单一数据库会话处理整个撤单流程，确保数据一致性。
    每个订单独立处理，失败不影响其他订单。
    """
    try:
        from app.config import settings
        
        if not settings.enable_auto_cancel:
            return
        
        from app.db import SessionLocal
        from app.models.order import Order, OrderStatus
        from executor.future_executor import get_executor
        from sqlalchemy import func as sql_func
        from sqlalchemy.orm import Session
        
        executor = get_executor()
        
        # 使用单一数据库会话处理整个流程
        with SessionLocal() as db:
            try:
                # 获取数据库当前时间
                db_now = db.query(sql_func.now()).scalar()
                
                # 查询超时未成交的订单 - 使用FOR UPDATE锁定行，防止并发修改
                # 基于updated_at判断超时，确保考虑订单的最后活跃时间
                timeout_orders = db.query(Order).filter(
                    Order.status.in_([OrderStatus.pending, OrderStatus.submitted, OrderStatus.partial_filled]),
                    Order.updated_at < db_now - timedelta(seconds=settings.order_timeout_seconds)
                ).with_for_update().all()  # 添加行级锁
                
                if not timeout_orders:
                    db.commit()  # 释放锁
                    return
                
                logger.info(f"Found {len(timeout_orders)} timed-out orders to cancel")
                
                # 逐个处理超时订单
                for order in timeout_orders:
                    try:
                        # 再次检查订单状态（确保在锁内状态未变更）
                        if order.status not in [OrderStatus.pending, OrderStatus.submitted, OrderStatus.partial_filled]:
                            logger.info(f"Order {order.order_id} status changed, skip")
                            continue
                        
                        # 执行撤单
                        cancel_result = executor.cancel_order(order.order_id)
                        if cancel_result:
                            # 更新订单状态
                            order.status = OrderStatus.canceled
                            logger.info(f"Auto cancel success: {order.order_id}")
                        else:
                            logger.warning(f"Auto cancel failed: {order.order_id}")
                    except Exception as e:
                        logger.error(f"Auto cancel exception: {order.order_id}, error: {e}")
                        # 单个订单失败不影响其他订单
                
                # 提交所有变更
                db.commit()
                logger.info(f"Auto cancel task done, processed {len(timeout_orders)} orders")
                
            except Exception as e:
                logger.error(f"DB operation exception: {e}")
                db.rollback()
                raise
    except Exception as e:
        logger.error(f"Check timeout orders exception: {e}")


def start_scheduler():
    """启动定时任务调度器"""
    from app.config import settings
    
    scheduler.add_job(
        daily_backup,
        CronTrigger(hour=settings.backup_hour, minute=0),
        id="daily_backup",
        name="daily_db_backup",
        replace_existing=True
    )
    
    scheduler.add_job(
        cleanup_old_logs,
        CronTrigger(hour=settings.cleanup_hour, minute=0),
        id="cleanup_logs",
        name="cleanup_logs",
        replace_existing=True
    )
    
    scheduler.add_job(
        verify_backup_integrity,
        CronTrigger(hour=settings.verify_hour, minute=0),
        id="verify_backup",
        name="verify_backup",
        replace_existing=True
    )
    
    # 每分钟检查一次超时订单
    scheduler.add_job(
        check_timeout_orders,
        'interval',
        minutes=1,
        id="check_timeout_orders",
        name="check_timeout_orders",
        replace_existing=True
    )
    
    scheduler.start()
    logger.info("Scheduler started")
    logger.info(f"  - daily backup: {settings.backup_hour:02d}:00")
    logger.info(f"  - cleanup logs: {settings.cleanup_hour:02d}:00")
    logger.info(f"  - verify backup: {settings.verify_hour:02d}:00")
    logger.info("  - check timeout orders: every minute")


def stop_scheduler():
    """停止定时任务调度器"""
    scheduler.shutdown()
    logger.info("Scheduler stopped")


if __name__ == "__main__":
    from app.core.logging import setup_logging
    setup_logging()
    
    print("启动定时任务调度器...")
    start_scheduler()
    
    try:
        while True:
            import time
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n停止调度器...")
        stop_scheduler()
