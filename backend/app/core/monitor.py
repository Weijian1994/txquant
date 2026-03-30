"""
系统监控模块
"""
import time
import psutil
import logging
from typing import Dict, List, Optional
import threading
from datetime import datetime

from app.core.cache import cache

logger = logging.getLogger(__name__)

class SystemMonitor:
    """系统监控类"""
    
    def __init__(self):
        self.metrics = {
            "api_calls": {},  # API调用统计
            "system": {},  # 系统资源使用情况
            "trading": {},  # 交易执行状态
            "errors": {},  # 错误统计
            "strategy": {},  # 策略执行状态
            "market": {},  # 市场数据状态
            "database": {}  # 数据库查询统计
        }
        self.alerts = []  # 告警列表
        self.alert_thresholds = {
            "api_error_rate": 0.1,  # API错误率阈值
            "api_response_time": 1000,  # API响应时间阈值（毫秒）
            "cpu_usage": 80,  # CPU使用率阈值
            "memory_usage": 80,  # 内存使用率阈值
            "disk_usage": 80,  # 磁盘使用率阈值
            "trade_execution_error": 0.1,  # 交易执行错误率阈值
            "websocket_connections": 100,  # WebSocket连接数阈值
            "websocket_message_delay": 500,  # WebSocket消息延迟阈值（毫秒）
            "strategy_error_rate": 0.1,  # 策略执行错误率阈值
            "market_data_delay": 10,  # 市场数据延迟阈值（秒）
            "order_execution_time": 500,  # 订单执行时间阈值（毫秒）
            "database_query_time": 500  # 数据库查询时间阈值（毫秒）
        }
        self.monitoring_thread = None
        self.running = False
    
    def start_monitoring(self):
        """开始监控"""
        if not self.running:
            self.running = True
            self.monitoring_thread = threading.Thread(target=self._monitor_loop)
            self.monitoring_thread.daemon = True
            self.monitoring_thread.start()
            logger.info("系统监控已启动")
    
    def stop_monitoring(self):
        """停止监控"""
        if self.running:
            self.running = False
            if self.monitoring_thread:
                self.monitoring_thread.join()
            logger.info("系统监控已停止")
    
    def _monitor_loop(self):
        """监控循环"""
        while self.running:
            try:
                # 收集系统资源使用情况
                self._collect_system_metrics()
                # 检查告警阈值
                self._check_alert_thresholds()
                # 清理过期告警
                self._cleanup_alerts()
            except Exception as e:
                logger.error(f"监控循环错误: {e}")
            time.sleep(60)  # 每分钟收集一次
    
    def _collect_system_metrics(self):
        """收集系统资源使用情况（非阻塞模式）"""
        try:
            # CPU使用率 - 非阻塞模式（interval=None）
            # 第一次调用会返回0，因为需要基准数据，后续调用会返回差值
            cpu_usage = psutil.cpu_percent(interval=None)
            
            # 如果返回0，可能是第一次调用，尝试获取上次的值
            if cpu_usage == 0 and "system" in self.metrics:
                cpu_usage = self.metrics["system"].get("cpu_usage", 0)
            
            # 内存使用率
            memory = psutil.virtual_memory()
            memory_usage = memory.percent
            
            # 磁盘使用率
            disk = psutil.disk_usage('/')
            disk_usage = disk.percent
            
            # 网络连接数（限制数量，避免过多时影响性能）
            try:
                connections = len(psutil.net_connections(kind='inet'))
            except:
                connections = 0
            
            self.metrics["system"] = {
                "cpu_usage": cpu_usage,
                "memory_usage": memory_usage,
                "disk_usage": disk_usage,
                "connections": connections,
                "timestamp": datetime.now().isoformat()
            }
            
            # 缓存系统指标
            if cache:
                cache.set("monitor:system", self.metrics["system"], expire=3600)
        except Exception as e:
            logger.error(f"收集系统指标失败: {e}")
    
    def _check_alert_thresholds(self):
        """检查告警阈值"""
        # 检查系统资源使用情况
        if "system" in self.metrics:
            system = self.metrics["system"]
            if system.get("cpu_usage", 0) > self.alert_thresholds["cpu_usage"]:
                self._add_alert("CPU使用率过高", f"CPU使用率: {system['cpu_usage']}%")
            if system.get("memory_usage", 0) > self.alert_thresholds["memory_usage"]:
                self._add_alert("内存使用率过高", f"内存使用率: {system['memory_usage']}%")
            if system.get("disk_usage", 0) > self.alert_thresholds["disk_usage"]:
                self._add_alert("磁盘使用率过高", f"磁盘使用率: {system['disk_usage']}%")
        
        # 检查WebSocket连接数和消息延迟
        try:
            from app.core.websocket_monitor import websocket_monitor
            stats = websocket_monitor.get_stats()
            connection_count = stats.get("connection_count", 0)
            avg_message_time = stats.get("avg_message_time_ms", 0)
            
            if connection_count > self.alert_thresholds["websocket_connections"]:
                self._add_alert("WebSocket连接数过高", f"连接数: {connection_count}")
            if avg_message_time > self.alert_thresholds["websocket_message_delay"]:
                self._add_alert("WebSocket消息延迟过高", f"平均延迟: {avg_message_time:.2f}ms")
        except Exception as e:
            logger.debug(f"检查WebSocket告警阈值失败: {e}")
        
        # 检查交易系统状态
        try:
            # 检查策略引擎状态
            engine_status = cache.get("service:status:tqsdk")
            if engine_status == "error":
                self._add_alert("策略引擎连接失败", "TQSDK 连接异常，可能影响交易执行")
            
            # 检查风险度
            risk_degree_sim = cache.get("risk:degree:sim")
            if risk_degree_sim and risk_degree_sim > 90:
                self._add_alert("模拟盘风险度过高", f"当前风险度: {risk_degree_sim}%")
            
            risk_degree_real = cache.get("risk:degree:real")
            if risk_degree_real and risk_degree_real > 90:
                self._add_alert("实盘风险度过高", f"当前风险度: {risk_degree_real}%")
        except Exception as e:
            logger.debug(f"检查交易系统状态失败: {e}")
    
    def _add_alert(self, title: str, message: str):
        """添加告警"""
        alert = {
            "id": int(time.time() * 1000),
            "title": title,
            "message": message,
            "timestamp": datetime.now().isoformat(),
            "status": "unresolved"
        }
        self.alerts.append(alert)
        # 缓存告警
        if cache:
            alerts = cache.get("monitor:alerts") or []
            alerts.append(alert)
            # 只保留最近100条告警
            if len(alerts) > 100:
                alerts = alerts[-100:]
            cache.set("monitor:alerts", alerts, expire=86400)
        logger.warning(f"告警: {title} - {message}")
    
    def _cleanup_alerts(self):
        """清理过期告警"""
        # 只保留24小时内的告警
        now = time.time()
        self.alerts = [alert for alert in self.alerts if now - datetime.fromisoformat(alert["timestamp"]).timestamp() < 86400]
    
    def record_api_call(self, endpoint: str, status_code: int, duration: float):
        """记录API调用"""
        if endpoint not in self.metrics["api_calls"]:
            self.metrics["api_calls"][endpoint] = {
                "total": 0,
                "success": 0,
                "error": 0,
                "total_duration": 0,
                "last_call": datetime.now().isoformat()
            }
        
        self.metrics["api_calls"][endpoint]["total"] += 1
        self.metrics["api_calls"][endpoint]["total_duration"] += duration
        if status_code >= 400:
            self.metrics["api_calls"][endpoint]["error"] += 1
        else:
            self.metrics["api_calls"][endpoint]["success"] += 1
        self.metrics["api_calls"][endpoint]["last_call"] = datetime.now().isoformat()
        
        # 检查API错误率
        error_rate = self.metrics["api_calls"][endpoint]["error"] / self.metrics["api_calls"][endpoint]["total"]
        if error_rate > self.alert_thresholds["api_error_rate"]:
            self._add_alert(
                f"API错误率过高", 
                f"端点: {endpoint}, 错误率: {error_rate:.2f}"
            )
        
        # 检查API响应时间
        avg_duration = self.metrics["api_calls"][endpoint]["total_duration"] / self.metrics["api_calls"][endpoint]["total"]
        if avg_duration > self.alert_thresholds["api_response_time"]:
            self._add_alert(
                f"API响应时间过长", 
                f"端点: {endpoint}, 平均响应时间: {avg_duration:.2f}ms"
            )
        
        # 缓存API调用统计
        if cache:
            cache.set("monitor:api_calls", self.metrics["api_calls"], expire=3600)
    
    def record_database_query(self, query: str, duration: float, success: bool = True):
        """记录数据库查询"""
        # 简化查询名称，只保留表名或操作类型
        import re
        simplified_query = re.sub(r'\s+', ' ', query.strip())
        if simplified_query.startswith('SELECT'):
            table_match = re.search(r'FROM\s+(\w+)', simplified_query, re.IGNORECASE)
            if table_match:
                simplified_query = f"SELECT FROM {table_match.group(1)}"
            else:
                simplified_query = "SELECT"
        elif simplified_query.startswith('INSERT'):
            table_match = re.search(r'INTO\s+(\w+)', simplified_query, re.IGNORECASE)
            if table_match:
                simplified_query = f"INSERT INTO {table_match.group(1)}"
            else:
                simplified_query = "INSERT"
        elif simplified_query.startswith('UPDATE'):
            table_match = re.search(r'UPDATE\s+(\w+)', simplified_query, re.IGNORECASE)
            if table_match:
                simplified_query = f"UPDATE {table_match.group(1)}"
            else:
                simplified_query = "UPDATE"
        elif simplified_query.startswith('DELETE'):
            table_match = re.search(r'FROM\s+(\w+)', simplified_query, re.IGNORECASE)
            if table_match:
                simplified_query = f"DELETE FROM {table_match.group(1)}"
            else:
                simplified_query = "DELETE"
        
        if simplified_query not in self.metrics["database"]:
            self.metrics["database"][simplified_query] = {
                "total": 0,
                "success": 0,
                "error": 0,
                "total_duration": 0,
                "last_query": datetime.now().isoformat()
            }
        
        self.metrics["database"][simplified_query]["total"] += 1
        self.metrics["database"][simplified_query]["total_duration"] += duration
        if success:
            self.metrics["database"][simplified_query]["success"] += 1
        else:
            self.metrics["database"][simplified_query]["error"] += 1
        self.metrics["database"][simplified_query]["last_query"] = datetime.now().isoformat()
        
        # 检查数据库查询时间
        avg_duration = self.metrics["database"][simplified_query]["total_duration"] / self.metrics["database"][simplified_query]["total"]
        if avg_duration > self.alert_thresholds["database_query_time"]:
            self._add_alert(
                f"数据库查询时间过长", 
                f"查询: {simplified_query}, 平均时间: {avg_duration:.2f}ms"
            )
        
        # 缓存数据库查询统计
        if cache:
            cache.set("monitor:database", self.metrics["database"], expire=3600)
    
    def record_trade_execution(self, symbol: str, status: str, duration: float):
        """记录交易执行"""
        if symbol not in self.metrics["trading"]:
            self.metrics["trading"][symbol] = {
                "total": 0,
                "success": 0,
                "error": 0,
                "total_duration": 0,
                "last_execution": datetime.now().isoformat()
            }
        
        self.metrics["trading"][symbol]["total"] += 1
        self.metrics["trading"][symbol]["total_duration"] += duration
        if status == "success":
            self.metrics["trading"][symbol]["success"] += 1
        else:
            self.metrics["trading"][symbol]["error"] += 1
        self.metrics["trading"][symbol]["last_execution"] = datetime.now().isoformat()
        
        # 检查交易执行错误率
        error_rate = self.metrics["trading"][symbol]["error"] / self.metrics["trading"][symbol]["total"]
        if error_rate > self.alert_thresholds["trade_execution_error"]:
            self._add_alert(
                f"交易执行错误率过高", 
                f"品种: {symbol}, 错误率: {error_rate:.2f}"
            )
        
        # 检查订单执行时间
        avg_duration = self.metrics["trading"][symbol]["total_duration"] / self.metrics["trading"][symbol]["total"]
        if avg_duration > self.alert_thresholds["order_execution_time"]:
            self._add_alert(
                f"订单执行时间过长", 
                f"品种: {symbol}, 平均执行时间: {avg_duration:.2f}ms"
            )
        
        # 缓存交易执行统计
        if cache:
            cache.set("monitor:trading", self.metrics["trading"], expire=3600)
    
    def record_strategy_execution(self, strategy: str, status: str, duration: float):
        """记录策略执行"""
        if strategy not in self.metrics["strategy"]:
            self.metrics["strategy"][strategy] = {
                "total": 0,
                "success": 0,
                "error": 0,
                "total_duration": 0,
                "last_execution": datetime.now().isoformat()
            }
        
        self.metrics["strategy"][strategy]["total"] += 1
        self.metrics["strategy"][strategy]["total_duration"] += duration
        if status == "success":
            self.metrics["strategy"][strategy]["success"] += 1
        else:
            self.metrics["strategy"][strategy]["error"] += 1
        self.metrics["strategy"][strategy]["last_execution"] = datetime.now().isoformat()
        
        # 检查策略执行错误率
        error_rate = self.metrics["strategy"][strategy]["error"] / self.metrics["strategy"][strategy]["total"]
        if error_rate > self.alert_thresholds["strategy_error_rate"]:
            self._add_alert(
                f"策略执行错误率过高", 
                f"策略: {strategy}, 错误率: {error_rate:.2f}"
            )
        
        # 缓存策略执行统计
        if cache:
            cache.set("monitor:strategy", self.metrics["strategy"], expire=3600)
    
    def get_metrics(self) -> Dict:
        """获取监控指标"""
        return self.metrics
    
    def get_alerts(self) -> List[Dict]:
        """获取告警列表"""
        return self.alerts
    
    def resolve_alert(self, alert_id: int):
        """解决告警"""
        for alert in self.alerts:
            if alert["id"] == alert_id:
                alert["status"] = "resolved"
                # 更新缓存
                if cache:
                    alerts = cache.get("monitor:alerts") or []
                    for a in alerts:
                        if a["id"] == alert_id:
                            a["status"] = "resolved"
                    cache.set("monitor:alerts", alerts, expire=86400)
                break

# 创建全局监控实例
monitor = SystemMonitor()