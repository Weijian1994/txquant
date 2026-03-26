"""
中国市场监控和告警系统

实现针对中国市场的监控指标和告警机制
"""
import time
import logging
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


class ChinaMarketMonitor:
    """中国市场监控器"""
    
    def __init__(self):
        self.metrics = {
            'stock': {
                'order_rate': 0,  # 每秒订单数
                'trade_volume': 0,  # 交易量
                'position_value': 0,  # 持仓价值
                'pnl': 0,  # 盈亏
                'max_drawdown': 0,  # 最大回撤
                'win_rate': 0,  # 胜率
            },
            'futures': {
                'order_rate': 0,
                'trade_volume': 0,
                'position_value': 0,
                'pnl': 0,
                'max_drawdown': 0,
                'win_rate': 0,
            }
        }
        self.alerts = []
        self.alert_thresholds = {
            'order_rate': 200,  # 每秒订单数阈值
            'position_value': 500000,  # 持仓价值阈值
            'drawdown': 0.1,  # 回撤阈值
            'pnl': -10000,  # 亏损阈值
        }
        self.is_running = False
        self.monitor_thread = None
    
    def start_monitoring(self):
        """开始监控"""
        if not self.is_running:
            self.is_running = True
            self.monitor_thread = threading.Thread(target=self._monitor_loop)
            self.monitor_thread.daemon = True
            self.monitor_thread.start()
            logger.info("中国市场监控系统已启动")
    
    def stop_monitoring(self):
        """停止监控"""
        self.is_running = False
        if self.monitor_thread:
            self.monitor_thread.join()
        logger.info("中国市场监控系统已停止")
    
    def _monitor_loop(self):
        """监控循环"""
        while self.is_running:
            try:
                # 收集指标
                self._collect_metrics()
                # 检查告警
                self._check_alerts()
                # 每5秒检查一次
                time.sleep(5)
            except Exception as e:
                logger.error(f"监控循环出错: {e}")
                time.sleep(5)
    
    def _collect_metrics(self):
        """收集监控指标"""
        # 这里应该从执行器获取实际数据
        # 简化处理，使用模拟数据
        import random
        
        # 模拟股票市场指标
        self.metrics['stock']['order_rate'] = random.randint(0, 300)
        self.metrics['stock']['trade_volume'] = random.randint(1000, 100000)
        self.metrics['stock']['position_value'] = random.randint(100000, 1000000)
        self.metrics['stock']['pnl'] = random.randint(-20000, 20000)
        self.metrics['stock']['max_drawdown'] = random.uniform(0, 0.2)
        self.metrics['stock']['win_rate'] = random.uniform(0, 1)
        
        # 模拟期货市场指标
        self.metrics['futures']['order_rate'] = random.randint(0, 300)
        self.metrics['futures']['trade_volume'] = random.randint(1000, 100000)
        self.metrics['futures']['position_value'] = random.randint(100000, 1000000)
        self.metrics['futures']['pnl'] = random.randint(-20000, 20000)
        self.metrics['futures']['max_drawdown'] = random.uniform(0, 0.2)
        self.metrics['futures']['win_rate'] = random.uniform(0, 1)
    
    def _check_alerts(self):
        """检查告警"""
        # 检查股票市场告警
        if self.metrics['stock']['order_rate'] > self.alert_thresholds['order_rate']:
            self._add_alert('stock', 'order_rate', f"股票订单频率过高: {self.metrics['stock']['order_rate']}/秒")
        
        if self.metrics['stock']['position_value'] > self.alert_thresholds['position_value']:
            self._add_alert('stock', 'position_value', f"股票持仓价值过高: {self.metrics['stock']['position_value']}")
        
        if self.metrics['stock']['max_drawdown'] > self.alert_thresholds['drawdown']:
            self._add_alert('stock', 'drawdown', f"股票最大回撤过大: {self.metrics['stock']['max_drawdown']:.2%}")
        
        if self.metrics['stock']['pnl'] < self.alert_thresholds['pnl']:
            self._add_alert('stock', 'pnl', f"股票亏损过大: {self.metrics['stock']['pnl']}")
        
        # 检查期货市场告警
        if self.metrics['futures']['order_rate'] > self.alert_thresholds['order_rate']:
            self._add_alert('futures', 'order_rate', f"期货订单频率过高: {self.metrics['futures']['order_rate']}/秒")
        
        if self.metrics['futures']['position_value'] > self.alert_thresholds['position_value']:
            self._add_alert('futures', 'position_value', f"期货持仓价值过高: {self.metrics['futures']['position_value']}")
        
        if self.metrics['futures']['max_drawdown'] > self.alert_thresholds['drawdown']:
            self._add_alert('futures', 'drawdown', f"期货最大回撤过大: {self.metrics['futures']['max_drawdown']:.2%}")
        
        if self.metrics['futures']['pnl'] < self.alert_thresholds['pnl']:
            self._add_alert('futures', 'pnl', f"期货亏损过大: {self.metrics['futures']['pnl']}")
    
    def _add_alert(self, market: str, metric: str, message: str):
        """添加告警"""
        alert = {
            'timestamp': datetime.now(),
            'market': market,
            'metric': metric,
            'message': message,
            'status': 'active'
        }
        self.alerts.append(alert)
        logger.warning(f"告警: {message}")
        # 这里可以添加告警通知逻辑，如短信、邮件等
    
    def get_metrics(self) -> Dict[str, Dict[str, float]]:
        """获取监控指标"""
        return self.metrics
    
    def get_alerts(self) -> List[Dict[str, Any]]:
        """获取告警列表"""
        return self.alerts
    
    def clear_alerts(self):
        """清除所有告警"""
        self.alerts = []
    
    def get_health_status(self) -> Dict[str, str]:
        """获取系统健康状态"""
        status = {
            'stock': 'healthy',
            'futures': 'healthy',
            'overall': 'healthy'
        }
        
        # 检查股票市场状态
        if any(alert['market'] == 'stock' and alert['status'] == 'active' for alert in self.alerts):
            status['stock'] = 'warning'
        
        # 检查期货市场状态
        if any(alert['market'] == 'futures' and alert['status'] == 'active' for alert in self.alerts):
            status['futures'] = 'warning'
        
        # 检查整体状态
        if status['stock'] == 'warning' or status['futures'] == 'warning':
            status['overall'] = 'warning'
        
        return status


# 单例模式
_monitor_instance = None

def get_china_market_monitor() -> ChinaMarketMonitor:
    """获取中国市场监控器实例"""
    global _monitor_instance
    if _monitor_instance is None:
        _monitor_instance = ChinaMarketMonitor()
    return _monitor_instance
