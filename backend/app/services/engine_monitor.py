"""
交易引擎监控服务
监控策略配置和状态，当满足条件时自动启动交易引擎
"""
import time
import logging
import subprocess
import os
import psutil
from datetime import datetime
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.strategy import Strategy, StrategyStatus
from app.core.cache import cache

logger = logging.getLogger(__name__)


class EngineMonitor:
    """交易引擎监控器"""
    
    def __init__(self):
        self.last_check_time = 0
        self.check_interval = 30  # 检查间隔（秒）
        self.engine_process = None
        
    def is_engine_running(self) -> bool:
        """检查交易引擎是否正在运行
        
        Returns:
            bool: 交易引擎是否正在运行
        """
        # 检查是否有运行中的交易引擎进程
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if proc.info['name'] == 'python.exe' or proc.info['name'] == 'python':
                    cmdline = proc.info['cmdline']
                    if cmdline and any('engine/runner.py' in arg for arg in cmdline):
                        return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return False
    
    def stop(self):
        """停止交易引擎"""
        # 检查是否有运行中的交易引擎进程
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if proc.info['name'] == 'python.exe' or proc.info['name'] == 'python':
                    cmdline = proc.info['cmdline']
                    if cmdline and (any('engine/runner.py' in arg for arg in cmdline) or any('engine.runner' in arg for arg in cmdline)):
                        proc.terminate()
                        proc.wait(timeout=5)
                        logger.info(f"交易引擎进程已停止，PID: {proc.info['pid']}")
                        return True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.TimeoutExpired):
                pass
        logger.warning("没有找到运行中的交易引擎进程")
        return False

# 单例模式
g_engine_monitor = None

def get_engine_monitor() -> EngineMonitor:
    """获取交易引擎监控器实例
    
    Returns:
        EngineMonitor: 交易引擎监控器实例
    """
    global g_engine_monitor
    if g_engine_monitor is None:
        g_engine_monitor = EngineMonitor()
    return g_engine_monitor
