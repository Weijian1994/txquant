"""
日志配置模块
"""
import os
import logging
import time
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from app.config import settings

# 日志目录
LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

# 日志文件名
LOG_FILE = os.path.join(LOG_DIR, "txquant.log")

# 日志配置
def setup_logging():
    """设置日志配置"""
    # 创建根日志记录器
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)
    
    # 清除现有处理器
    logger.handlers.clear()
    
    # 控制台处理器
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # 文件处理器（按大小轮转）
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,  # 保留5个备份
        encoding='utf-8'  # 设置文件编码为utf-8
    )
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d - %(message)s')
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)
    
    # 按日期轮转的文件处理器
    time_file_handler = TimedRotatingFileHandler(
        os.path.join(LOG_DIR, "txquant.log"),
        when="midnight",
        interval=1,
        backupCount=30,  # 保留30天的日志
        encoding='utf-8'
    )
    time_file_handler.setLevel(logging.DEBUG)
    time_file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d - %(message)s')
    time_file_handler.setFormatter(time_file_formatter)
    logger.addHandler(time_file_handler)
    
    # 禁用某些库的日志
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('tqsdk').setLevel(logging.WARNING)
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

# 初始化日志
setup_logging()

# 创建全局日志记录器
logger = logging.getLogger(__name__)
