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
        result = create_backup(note="每日自动备份")
        if result.get("success"):
            logger.info(f"每日备份完成: {result['backup']['filename']}")
        else:
            logger.error(f"每日备份失败: {result.get('error')}")
    except Exception as e:
        logger.error(f"每日备份异常: {e}")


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
            logger.info(f"清理过期日志文件: {cleaned} 个")
    except Exception as e:
        logger.error(f"清理过期日志异常: {e}")


def verify_backup_integrity():
    """验证备份完整性"""
    try:
        from scripts.db_backup import list_backups, verify_backup
        
        backups = list_backups()
        latest = backups.get("backups", [])[0] if backups.get("backups") else None
        
        if latest:
            result = verify_backup(latest["filename"])
            if result.get("hash_valid") and result.get("db_integrity"):
                logger.info(f"备份验证通过: {latest['filename']}")
            else:
                logger.warning(f"备份验证失败: {latest['filename']}, 结果: {result}")
    except Exception as e:
        logger.error(f"备份验证异常: {e}")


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
                
                logger.info(f"发现 {len(timeout_orders)} 个超时订单需要撤单")
                
                # 逐个处理超时订单
                for order in timeout_orders:
                    try:
                        # 再次检查订单状态（确保在锁内状态未变更）
                        if order.status not in [OrderStatus.pending, OrderStatus.submitted, OrderStatus.partial_filled]:
                            logger.info(f"订单 {order.order_id} 状态已变更，跳过")
                            continue
                        
                        # 执行撤单
                        cancel_result = executor.cancel_order(order.order_id)
                        if cancel_result:
                            # 更新订单状态
                            order.status = OrderStatus.canceled
                            logger.info(f"自动撤单成功: {order.order_id}")
                        else:
                            logger.warning(f"自动撤单失败: {order.order_id}")
                    except Exception as e:
                        logger.error(f"自动撤单异常: {order.order_id}, 错误: {e}")
                        # 单个订单失败不影响其他订单
                
                # 提交所有变更
                db.commit()
                logger.info(f"自动撤单任务完成，共处理 {len(timeout_orders)} 个订单")
                
            except Exception as e:
                logger.error(f"数据库操作异常: {e}")
                db.rollback()
                raise
    except Exception as e:
        logger.error(f"检查超时订单异常: {e}")


def start_scheduler():
    """启动定时任务调度器"""
    from app.config import settings
    
    scheduler.add_job(
        daily_backup,
        CronTrigger(hour=settings.backup_hour, minute=0),
        id="daily_backup",
        name="每日数据库备份",
        replace_existing=True
    )
    
    scheduler.add_job(
        cleanup_old_logs,
        CronTrigger(hour=settings.cleanup_hour, minute=0),
        id="cleanup_logs",
        name="清理过期日志",
        replace_existing=True
    )
    
    scheduler.add_job(
        verify_backup_integrity,
        CronTrigger(hour=settings.verify_hour, minute=0),
        id="verify_backup",
        name="验证备份完整性",
        replace_existing=True
    )
    
    # 每分钟检查一次超时订单
    scheduler.add_job(
        check_timeout_orders,
        'interval',
        minutes=1,
        id="check_timeout_orders",
        name="检查超时订单并自动撤单",
        replace_existing=True
    )
    
    scheduler.start()
    logger.info("定时任务调度器已启动")
    logger.info(f"  - 每日备份: 凌晨 {settings.backup_hour:02d}:00")
    logger.info(f"  - 清理日志: 凌晨 {settings.cleanup_hour:02d}:00")
    logger.info(f"  - 验证备份: 凌晨 {settings.verify_hour:02d}:00")
    logger.info("  - 检查超时订单: 每分钟")


def stop_scheduler():
    """停止定时任务调度器"""
    scheduler.shutdown()
    logger.info("定时任务调度器已停止")


if __name__ == "__main__":
    from app.core.logging import setup_logging
    setup_logging()
    
    print("启动定时任务调度器...")
    start_scheduler()
    
    try:
        while True:
            pass
    except KeyboardInterrupt:
        print("\n停止调度器...")
        stop_scheduler()
