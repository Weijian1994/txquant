"""
定时任务调度器
用于执行定时备份、日志清理等合规任务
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
    
    scheduler.start()
    logger.info("定时任务调度器已启动")
    logger.info(f"  - 每日备份: 凌晨 {settings.backup_hour:02d}:00")
    logger.info(f"  - 清理日志: 凌晨 {settings.cleanup_hour:02d}:00")
    logger.info(f"  - 验证备份: 凌晨 {settings.verify_hour:02d}:00")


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
