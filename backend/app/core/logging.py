"""
日志配置模块
"""
import os
import logging
from logging.handlers import RotatingFileHandler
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
    
    # 文件处理器（带轮转）
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5  # 保留5个备份
    )
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)
    
    # 禁用某些库的日志
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('tqsdk').setLevel(logging.WARNING)
    logging.getLogger('akshare').setLevel(logging.WARNING)
    
    return logger

# 初始化日志
setup_logging()
