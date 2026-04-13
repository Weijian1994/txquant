"""
日志配置模块
"""
import os
import logging
import time
import sys
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from app.config import settings

# 日志目录
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

# 日志文件名
_PID = os.getpid()
LOG_FILE = os.path.join(LOG_DIR, f"txquant.{_PID}.log") if getattr(settings, "app_env", "dev") == "dev" else os.path.join(LOG_DIR, "txquant.log")

# 日志配置
def setup_logging():
    """设置日志配置"""
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    # 创建根日志记录器
    logger = logging.getLogger()
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    logger.setLevel(getattr(logging, level_name, logging.INFO))
    
    # 清除现有处理器
    logger.handlers.clear()
    
    # 控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logger.level)
    console_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    is_testing = (getattr(settings, "app_env", "dev") == "test") or ("PYTEST_CURRENT_TEST" in os.environ)
    if not is_testing:
        file_handler = RotatingFileHandler(
            LOG_FILE,
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding='utf-8',
            delay=True,
        )
        file_handler.setLevel(logger.level)
        file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d - %(message)s')
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
    
    # 禁用某些库的日志
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('tqsdk').setLevel(logging.WARNING)
    logging.getLogger('shinny_structlog').setLevel(logging.WARNING)
    logging.getLogger('akshare').setLevel(logging.WARNING)
    logging.getLogger('fastapi').setLevel(logging.INFO)
    
    return logger

# 日志脱敏装饰器
def sensitive_log(func):
    """日志脱敏装饰器"""
    def wrapper(*args, **kwargs):
        # 对参数进行脱敏处理
        sensitive_args = []
        for arg in args:
            if isinstance(arg, str) and any(keyword in arg for keyword in ['password', 'token', 'secret']):
                sensitive_args.append('***')
            else:
                sensitive_args.append(arg)
        
        sensitive_kwargs = {}
        for key, value in kwargs.items():
            if 'password' in key.lower() or 'token' in key.lower() or 'secret' in key.lower():
                sensitive_kwargs[key] = '***'
            else:
                sensitive_kwargs[key] = value
        
        return func(*sensitive_args, **sensitive_kwargs)
    return wrapper

# 创建全局日志记录器
logger = logging.getLogger(__name__)
