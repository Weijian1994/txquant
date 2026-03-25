"""
告警通知模块 - 支持钉钉/企业微信通知
"""
import requests
import logging
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)


class AlertNotifier:
    """告警通知器"""
    
    def __init__(self):
        self._last_alert_time = {}
        self._alert_cooldown = 300  # 5分钟内不重复告警
    
    def _should_alert(self, alert_type: str) -> bool:
        """检查是否应该发送告警（避免频繁告警）"""
        import time
        current_time = time.time()
        last_time = self._last_alert_time.get(alert_type, 0)
        
        if current_time - last_time > self._alert_cooldown:
            self._last_alert_time[alert_type] = current_time
            return True
        return False
    
    def send_dingtalk(self, webhook: str, title: str, content: str) -> bool:
        """发送钉钉通知"""
        if not webhook:
            return False
        
        try:
            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "title": title,
                    "text": content
                }
            }
            response = requests.post(webhook, json=payload, timeout=5)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"发送钉钉通知失败: {e}")
            return False
    
    def send_wecom(self, webhook: str, title: str, content: str) -> bool:
        """发送企业微信通知"""
        if not webhook:
            return False
        
        try:
            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "content": f"### {title}\n\n{content}"
                }
            }
            response = requests.post(webhook, json=payload, timeout=5)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"发送企业微信通知失败: {e}")
            return False
    
    def alert_redis_down(self):
        """Redis 连接失败告警"""
        if not self._should_alert("redis_down"):
            return
        
        title = "⚠️ Redis 连接失败告警"
        content = f"""**天行量化交易系统告警**

**告警类型**: Redis 连接失败
**告警时间**: {self._get_current_time()}
**影响**: 系统已降级到内存缓存，多进程部署时数据可能不一致

**建议操作**:
1. 检查 Redis 服务是否运行
2. 检查 Redis 配置是否正确
3. 重启 Redis 服务

**系统**: 天行量化交易系统
"""
        
        self._send_alert(title, content)
    
    def alert_redis_recovered(self):
        """Redis 恢复通知"""
        title = "✅ Redis 连接已恢复"
        content = f"""**天行量化交易系统通知**

**通知类型**: Redis 连接恢复
**恢复时间**: {self._get_current_time()}
**状态**: 系统已切换回 Redis 缓存

**系统**: 天行量化交易系统
"""
        
        self._send_alert(title, content)
    
    def send_alert(self, title: str, message: str, level: str = "info") -> bool:
        """对外提供的发送告警接口 (带冷却机制)"""
        # 使用 title 作为告警类型的标识
        if not self._should_alert(title):
            return False
        return self._send_alert(title, message)
    
    def _send_alert(self, title: str, content: str) -> bool:
        """发送告警"""
        webhook_url = getattr(settings, 'alert_webhook_url', None)
        alert_type = getattr(settings, 'alert_type', 'dingtalk')
        
        if not webhook_url:
            logger.warning(f"未配置告警 Webhook，跳过告警: {title}")
            return False
        
        if alert_type == 'dingtalk':
            return self.send_dingtalk(webhook_url, title, content)
        elif alert_type == 'wecom':
            return self.send_wecom(webhook_url, title, content)
        else:
            logger.warning(f"未知的告警类型: {alert_type}")
            return False
    
    def _get_current_time(self) -> str:
        """获取当前时间字符串"""
        from datetime import datetime
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


notifier = AlertNotifier()
