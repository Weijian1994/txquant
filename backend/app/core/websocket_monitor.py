"""
WebSocket 连接监控系统

核心功能：
1. 实时跟踪 WebSocket 连接数和状态
2. 监控系统资源占用情况
3. 提供 API 端点获取监控数据
4. 记录连接历史和性能指标
"""
import psutil
import threading
from typing import Dict, List, Optional
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class WebSocketMonitor:
    """WebSocket 连接监控类"""
    
    def __init__(self):
        # 连接统计
        self._connection_count = 0
        self._user_connections: Dict[int, int] = {}  # 用户ID -> 连接数
        
        # 性能指标
        self._resource_metrics: List[Dict] = []
        self._message_times: List[float] = []
        
        # 连接历史
        self._connection_history: List[Dict] = []
        
        # 锁
        self._lock = threading.RLock()
        
        # 最大历史记录数
        self._max_history = 1000
        
    def add_connection(self, user_id: int):
        """添加新的 WebSocket 连接"""
        with self._lock:
            self._connection_count += 1
            if user_id in self._user_connections:
                self._user_connections[user_id] += 1
            else:
                self._user_connections[user_id] = 1
            
            # 记录连接历史
            self._connection_history.append({
                "timestamp": datetime.now().isoformat(),
                "event": "connect",
                "user_id": user_id,
                "connection_count": self._connection_count
            })
            
            # 限制历史记录数
            if len(self._connection_history) > self._max_history:
                self._connection_history = self._connection_history[-self._max_history:]
            
            logger.info(f"WebSocket 连接添加: 用户 {user_id}, 当前连接数: {self._connection_count}")
    
    def remove_connection(self, user_id: int):
        """移除 WebSocket 连接"""
        with self._lock:
            if self._connection_count > 0:
                self._connection_count -= 1
            
            if user_id in self._user_connections:
                if self._user_connections[user_id] > 1:
                    self._user_connections[user_id] -= 1
                else:
                    del self._user_connections[user_id]
            
            # 记录连接历史
            self._connection_history.append({
                "timestamp": datetime.now().isoformat(),
                "event": "disconnect",
                "user_id": user_id,
                "connection_count": self._connection_count
            })
            
            # 限制历史记录数
            if len(self._connection_history) > self._max_history:
                self._connection_history = self._connection_history[-self._max_history:]
            
            logger.info(f"WebSocket 连接移除: 用户 {user_id}, 当前连接数: {self._connection_count}")
    
    def record_message_time(self, processing_time: float):
        """记录消息处理时间"""
        with self._lock:
            self._message_times.append(processing_time)
            # 只保留最近 100 个记录
            if len(self._message_times) > 100:
                self._message_times = self._message_times[-100:]
    
    def get_resource_metrics(self) -> Dict:
        """获取系统资源指标（非阻塞模式）"""
        try:
            # 获取 CPU 使用率 - 使用非阻塞模式 (interval=None)
            cpu_percent = psutil.cpu_percent(interval=None)
            
            # 内存使用情况
            memory = psutil.virtual_memory()
            memory_percent = memory.percent
            memory_used = memory.used / 1024 / 1024  # 转换为 MB
            memory_total = memory.total / 1024 / 1024  # 转换为 MB
            
            # 网络连接情况
            net_io = psutil.net_io_counters()
            net_sent = net_io.bytes_sent / 1024 / 1024  # 转换为 MB
            net_recv = net_io.bytes_recv / 1024 / 1024  # 转换为 MB
            
            metrics = {
                "timestamp": datetime.now().isoformat(),
                "cpu_percent": cpu_percent,
                "memory_percent": memory_percent,
                "memory_used_mb": memory_used,
                "memory_total_mb": memory_total,
                "net_sent_mb": net_sent,
                "net_recv_mb": net_recv
            }
            
            with self._lock:
                self._resource_metrics.append(metrics)
                # 只保留最近 100 个记录
                if len(self._resource_metrics) > 100:
                    self._resource_metrics = self._resource_metrics[-100:]
            
            return metrics
        except Exception as e:
            logger.error(f"获取资源指标失败: {e}")
            return {
                "timestamp": datetime.now().isoformat(),
                "cpu_percent": 0.0,
                "memory_percent": 0.0,
                "memory_used_mb": 0.0,
                "memory_total_mb": 0.0,
                "net_sent_mb": 0.0,
                "net_recv_mb": 0.0
            }
    
    def get_stats(self) -> Dict:
        """获取 WebSocket 连接统计信息"""
        with self._lock:
            # 计算平均消息处理时间
            avg_message_time = sum(self._message_times) / len(self._message_times) if self._message_times else 0.0
            
            # 获取最新的资源指标
            latest_resource_metrics = self._resource_metrics[-1] if self._resource_metrics else self.get_resource_metrics()
            
            return {
                "timestamp": datetime.now().isoformat(),
                "connection_count": self._connection_count,
                "user_connections": self._user_connections,
                "user_count": len(self._user_connections),
                "avg_message_time_ms": avg_message_time * 1000,
                "resource_metrics": latest_resource_metrics,
                "connection_history": self._connection_history[-50:]  # 只返回最近 50 条历史记录
            }


# 单例实例
_websocket_monitor_instance: Optional[WebSocketMonitor] = None


def get_websocket_monitor() -> WebSocketMonitor:
    """获取 WebSocket 监控实例"""
    global _websocket_monitor_instance
    if _websocket_monitor_instance is None:
        _websocket_monitor_instance = WebSocketMonitor()
    return _websocket_monitor_instance


# 导出单例
websocket_monitor = get_websocket_monitor()
