"""
监控模块：负责监控系统运行状态并发送告警。
"""
import logging
import time
from typing import Dict, Any, List
from datetime import datetime

logger = logging.getLogger(__name__)


class Monitor:
    """监控器"""
    
    def __init__(self):
        """初始化监控器"""
        # 监控数据
        self.metrics = {
            'system': {
                'start_time': time.time(),
                'uptime': 0,
                'last_heartbeat': time.time(),
            },
            'trading': {
                'total_orders': 0,
                'successful_orders': 0,
                'failed_orders': 0,
                'last_order_time': None,
            },
            'risk': {
                'risk_triggers': 0,
                'last_risk_trigger_time': None,
            },
        }
        
        # 告警配置
        self.alerts = {
            'system': {
                'heartbeat_timeout': 60,  # 心跳超时时间（秒）
                'enabled': True,
            },
            'trading': {
                'order_failure_threshold': 5,  # 订单失败阈值
                'enabled': True,
            },
            'risk': {
                'risk_trigger_threshold': 3,  # 风控触发阈值
                'enabled': True,
            },
        }
        
        # 告警历史
        self.alert_history: List[Dict[str, Any]] = []
        
        # 监控间隔
        self.monitor_interval = 30  # 监控间隔（秒）
        
        # 最后监控时间
        self.last_monitor_time = time.time()
    
    def update_system_metrics(self):
        """更新系统指标"""
        current_time = time.time()
        self.metrics['system']['uptime'] = current_time - self.metrics['system']['start_time']
        self.metrics['system']['last_heartbeat'] = current_time
    
    def update_trading_metrics(self, success: bool):
        """更新交易指标
        
        Args:
            success: 交易是否成功
        """
        self.metrics['trading']['total_orders'] += 1
        if success:
            self.metrics['trading']['successful_orders'] += 1
        else:
            self.metrics['trading']['failed_orders'] += 1
        self.metrics['trading']['last_order_time'] = time.time()
    
    def update_risk_metrics(self):
        """更新风控指标"""
        self.metrics['risk']['risk_triggers'] += 1
        self.metrics['risk']['last_risk_trigger_time'] = time.time()
    
    def check_alerts(self) -> List[Dict[str, Any]]:
        """检查告警
        
        Returns:
            List[Dict[str, Any]]: 告警列表
        """
        current_time = time.time()
        alerts = []
        
        # 检查系统心跳
        if self.alerts['system']['enabled']:
            if current_time - self.metrics['system']['last_heartbeat'] > self.alerts['system']['heartbeat_timeout']:
                alerts.append({
                    'timestamp': current_time,
                    'type': 'system',
                    'level': 'warning',
                    'message': f'系统心跳超时，上次心跳时间: {datetime.fromtimestamp(self.metrics["system"]["last_heartbeat"]).strftime("%Y-%m-%d %H:%M:%S")}',
                })
        
        # 检查交易失败率
        if self.alerts['trading']['enabled']:
            if self.metrics['trading']['failed_orders'] >= self.alerts['trading']['order_failure_threshold']:
                failure_rate = (self.metrics['trading']['failed_orders'] / self.metrics['trading']['total_orders'] * 100) if self.metrics['trading']['total_orders'] > 0 else 0
                alerts.append({
                    'timestamp': current_time,
                    'type': 'trading',
                    'level': 'error',
                    'message': f'订单失败次数达到阈值，失败次数: {self.metrics["trading"]["failed_orders"]}, 失败率: {failure_rate:.2f}%',
                })
        
        # 检查风控触发
        if self.alerts['risk']['enabled']:
            if self.metrics['risk']['risk_triggers'] >= self.alerts['risk']['risk_trigger_threshold']:
                alerts.append({
                    'timestamp': current_time,
                    'type': 'risk',
                    'level': 'warning',
                    'message': f'风控触发次数达到阈值，触发次数: {self.metrics["risk"]["risk_triggers"]}',
                })
        
        # 添加到告警历史
        for alert in alerts:
            self.alert_history.append(alert)
            # 限制告警历史长度
            if len(self.alert_history) > 100:
                self.alert_history.pop(0)
        
        return alerts
    
    def get_system_status(self) -> Dict[str, Any]:
        """获取系统状态
        
        Returns:
            Dict[str, Any]: 系统状态
        """
        current_time = time.time()
        self.update_system_metrics()
        
        return {
            'timestamp': current_time,
            'uptime': self.metrics['system']['uptime'],
            'last_heartbeat': self.metrics['system']['last_heartbeat'],
            'trading': {
                'total_orders': self.metrics['trading']['total_orders'],
                'successful_orders': self.metrics['trading']['successful_orders'],
                'failed_orders': self.metrics['trading']['failed_orders'],
                'last_order_time': self.metrics['trading']['last_order_time'],
            },
            'risk': {
                'risk_triggers': self.metrics['risk']['risk_triggers'],
                'last_risk_trigger_time': self.metrics['risk']['last_risk_trigger_time'],
            },
            'alerts': self.alert_history[-10:],  # 最近10条告警
        }
    
    def send_alert(self, alert: Dict[str, Any]):
        """发送告警
        
        Args:
            alert: 告警信息
        """
        # 这里可以实现不同的告警方式，如邮件、短信、Webhook等
        # 目前只打印到日志
        level = alert.get('level', 'info')
        message = alert.get('message', '')
        alert_type = alert.get('type', 'unknown')
        
        if level == 'error':
            logger.error(f"[ALERT] [{alert_type}] {message}")
        elif level == 'warning':
            logger.warning(f"[ALERT] [{alert_type}] {message}")
        else:
            logger.info(f"[ALERT] [{alert_type}] {message}")
    
    def monitor(self):
        """执行监控"""
        current_time = time.time()
        if current_time - self.last_monitor_time >= self.monitor_interval:
            # 更新系统指标
            self.update_system_metrics()
            
            # 检查告警
            alerts = self.check_alerts()
            
            # 发送告警
            for alert in alerts:
                self.send_alert(alert)
            
            # 更新最后监控时间
            self.last_monitor_time = current_time


# 单例模式
_monitor_instance = None

def get_monitor() -> Monitor:
    """获取监控器实例"""
    global _monitor_instance
    if _monitor_instance is None:
        _monitor_instance = Monitor()
    return _monitor_instance
