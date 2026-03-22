"""
合规日志配置模块
符合中国程序化交易相关法律法规要求

监管要求：
1. 交易日志至少保存5年
2. 日志必须完整、真实、可追溯
3. 包含交易指令、成交记录、风控记录等
4. 日志不可篡改
"""
import os
import logging
import hashlib
import json
from datetime import datetime, timedelta
from logging.handlers import TimedRotatingFileHandler, RotatingFileHandler
from pathlib import Path

from app.config import settings

LOG_DIR = Path(__file__).parent.parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

TRADE_LOG_FILE = LOG_DIR / "trade.log"
SYSTEM_LOG_FILE = LOG_DIR / "system.log"
AUDIT_LOG_FILE = LOG_DIR / "audit.log"
LOG_MANIFEST_FILE = LOG_DIR / "manifest.json"


class ComplianceLogHandler(TimedRotatingFileHandler):
    """
    合规日志处理器
    - 按天轮转
    - 保留20年（7300天），符合中国证券期货监管要求
    - 自动计算日志文件哈希值用于完整性校验
    """
    
    def __init__(self, filename, backup_days=7300):
        super().__init__(
            filename=str(filename),
            when='midnight',
            interval=1,
            backupCount=backup_days,
            encoding='utf-8'
        )
        self.backup_days = backup_days
    
    def doRollover(self):
        if self.stream:
            self.stream.close()
            self.stream = None
        
        dfn = self.rotation_filename(self.baseFilename + "." + 
                                      datetime.now().strftime("%Y-%m-%d"))
        
        if os.path.exists(self.baseFilename):
            self._calculate_and_store_hash(self.baseFilename, dfn)
            os.rename(self.baseFilename, dfn)
        
        if self.backupCount > 0:
            self._cleanup_old_logs()
        
        self.stream = self._open()
        self._update_manifest()
    
    def _calculate_and_store_hash(self, source_file, dest_file):
        sha256_hash = hashlib.sha256()
        with open(source_file, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        
        hash_file = dest_file + ".sha256"
        with open(hash_file, "w") as f:
            f.write(f"{sha256_hash.hexdigest()}  {os.path.basename(dest_file)}\n")
    
    def _cleanup_old_logs(self):
        cutoff_date = datetime.now() - timedelta(days=self.backup_days)
        for log_file in LOG_DIR.glob("*.log.*"):
            try:
                date_str = log_file.suffix.lstrip('.')
                file_date = datetime.strptime(date_str, "%Y-%m-%d")
                if file_date < cutoff_date:
                    hash_file = str(log_file) + ".sha256"
                    log_file.unlink()
                    if os.path.exists(hash_file):
                        os.unlink(hash_file)
            except (ValueError, OSError):
                pass
    
    def _update_manifest(self):
        manifest = {
            "last_rotation": datetime.now().isoformat(),
            "backup_days": self.backup_days,
            "compliance_note": "日志保留符合中国证券期货监管要求，保存期限不少于20年"
        }
        
        log_files = []
        for log_file in LOG_DIR.glob("*.log*"):
            if log_file.is_file() and not log_file.suffix == '.sha256':
                stat = log_file.stat()
                log_files.append({
                    "file": log_file.name,
                    "size": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
                })
        
        manifest["log_files"] = log_files
        manifest["total_files"] = len(log_files)
        
        with open(LOG_MANIFEST_FILE, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)


class AuditLogFormatter(logging.Formatter):
    """审计日志格式化器 - 包含完整上下文信息"""
    
    def format(self, record):
        record.timestamp = datetime.now().isoformat()
        record.hostname = os.environ.get('COMPUTERNAME', 'unknown')
        
        base_format = (
            '{"timestamp": "%(timestamp)s", '
            '"level": "%(levelname)s", '
            '"logger": "%(name)s", '
            '"module": "%(module)s", '
            '"line": %(lineno)d, '
            '"hostname": "%(hostname)s", '
            '"message": %(message)s}'
        )
        
        self._style._fmt = base_format
        return super().format(record)


def setup_compliance_logging():
    """设置合规日志配置"""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.handlers.clear()
    
    trade_logger = logging.getLogger('trade')
    trade_logger.setLevel(logging.INFO)
    trade_handler = ComplianceLogHandler(TRADE_LOG_FILE)
    trade_handler.setFormatter(logging.Formatter(
        '%(asctime)s | %(levelname)s | %(message)s | %(module)s:%(lineno)d'
    ))
    trade_logger.addHandler(trade_handler)
    
    audit_logger = logging.getLogger('audit')
    audit_logger.setLevel(logging.INFO)
    audit_handler = ComplianceLogHandler(AUDIT_LOG_FILE)
    audit_handler.setFormatter(AuditLogFormatter())
    audit_logger.addHandler(audit_handler)
    
    system_handler = ComplianceLogHandler(SYSTEM_LOG_FILE)
    system_handler.setLevel(logging.INFO)
    system_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d - %(message)s'
    )
    system_handler.setFormatter(system_formatter)
    root_logger.addHandler(system_handler)
    
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)
    
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('tqsdk').setLevel(logging.WARNING)
    logging.getLogger('akshare').setLevel(logging.WARNING)
    logging.getLogger('fastapi').setLevel(logging.INFO)
    
    return root_logger


def log_trade_event(event_type: str, data: dict):
    """
    记录交易事件（符合监管要求）
    
    Args:
        event_type: 事件类型 (order, fill, cancel, reject, risk_alert)
        data: 事件数据
    """
    trade_logger = logging.getLogger('trade')
    
    required_fields = {
        'order': ['symbol', 'direction', 'price', 'quantity', 'order_type'],
        'fill': ['symbol', 'direction', 'price', 'quantity', 'order_id'],
        'cancel': ['order_id', 'reason'],
        'reject': ['order_id', 'reason'],
        'risk_alert': ['alert_type', 'details']
    }
    
    log_entry = {
        'event_type': event_type,
        'timestamp': datetime.now().isoformat(),
        'data': data
    }
    
    trade_logger.info(json.dumps(log_entry, ensure_ascii=False))


def log_audit_event(action: str, user: str, details: dict):
    """
    记录审计事件
    
    Args:
        action: 操作类型
        user: 操作用户
        details: 操作详情
    """
    audit_logger = logging.getLogger('audit')
    
    audit_entry = {
        'action': action,
        'user': user,
        'details': details
    }
    
    audit_logger.info(json.dumps(audit_entry, ensure_ascii=False))


def verify_log_integrity(log_file: str) -> dict:
    """
    验证日志文件完整性
    
    Args:
        log_file: 日志文件路径
    
    Returns:
        验证结果
    """
    result = {
        'file': log_file,
        'exists': False,
        'hash_valid': False,
        'hash_file_exists': False
    }
    
    if not os.path.exists(log_file):
        return result
    
    result['exists'] = True
    
    hash_file = log_file + ".sha256"
    if not os.path.exists(hash_file):
        return result
    
    result['hash_file_exists'] = True
    
    try:
        with open(hash_file, "r") as f:
            stored_hash = f.read().strip().split()[0]
        
        sha256_hash = hashlib.sha256()
        with open(log_file, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        
        result['hash_valid'] = (sha256_hash.hexdigest() == stored_hash)
        result['current_hash'] = sha256_hash.hexdigest()
        result['stored_hash'] = stored_hash
    except Exception as e:
        result['error'] = str(e)
    
    return result


setup_compliance_logging()
logger = logging.getLogger(__name__)
