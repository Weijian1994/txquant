"""推送通知服务"""

import requests
from py_vapid import Vapid
import json
import logging
import time

logger = logging.getLogger(__name__)

class PushService:
    """推送通知服务"""
    
    def __init__(self, private_key_pem):
        """初始化推送服务"""
        self.vapid = Vapid()
        self.vapid.private_key_pem = private_key_pem
    
    def send_notification(self, subscription, title, body, url=None, priority="normal"):
        """发送推送通知"""
        try:
            # 准备推送数据
            data = {
                "notification": {
                    "title": title,
                    "body": body,
                    "icon": "/favicon.ico",
                    "badge": "/favicon.ico",
                    "data": {
                        "url": url or "/",
                        "timestamp": int(time.time())
                    }
                }
            }
            
            # 生成VAPID头信息
            headers = {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.vapid.sign({'aud': subscription['endpoint']})
            }
            
            # 根据优先级设置不同的TTL
            ttl = 3600  # 默认1小时
            if priority == "high":
                ttl = 3600  # 高优先级保留1小时
            elif priority == "low":
                ttl = 86400  # 低优先级保留24小时
            
            headers["TTL"] = str(ttl)
            
            # 发送推送
            response = requests.post(
                subscription['endpoint'],
                headers=headers,
                data=json.dumps(data),
                timeout=10
            )
            
            if response.status_code == 201:
                logger.info(f"推送通知发送成功: {title}")
                return True
            else:
                logger.warning(f"推送通知发送失败: {response.status_code} - {response.text}")
                return False
        except Exception as e:
            logger.error(f"推送通知发送异常: {str(e)}")
            return False
    
    def send_to_user(self, user, title, body, url=None, priority="normal"):
        """向用户发送推送通知"""
        if not user or not user.push_subscription_dict:
            logger.warning("用户未订阅推送通知")
            return False
        
        return self.send_notification(
            user.push_subscription_dict,
            title,
            body,
            url,
            priority
        )
