"""推送通知服务"""

import requests
from py_vapid import Vapid
import json
import logging
import time
import threading
from functools import lru_cache
from typing import Dict, Any, Optional

from app.services.notification_formatter import NotificationFormatter

logger = logging.getLogger(__name__)

class PushService:
    """推送通知服务"""
    
    def __init__(self, private_key_pem):
        """初始化推送服务"""
        self.vapid = Vapid()
        self.vapid.private_key_pem = private_key_pem
        self.private_key_pem = private_key_pem  # 存储私钥，供后续使用
        self._lock = threading.RLock()  # 用于并发控制
        self._cache = {}  # 简单的缓存机制
    
    def send_notification(self, subscription, title, body, url=None, priority="normal"):
        """发送推送通知（兼容旧接口）"""
        try:
            # 验证订阅对象
            if not subscription or "endpoint" not in subscription:
                logger.warning("无效的推送订阅对象")
                return False
            
            # 验证endpoint格式
            if not subscription["endpoint"].startswith("https://"):
                logger.warning("推送订阅endpoint必须使用HTTPS")
                return False
            
            # 验证推送内容
            if not title or not body:
                logger.warning("推送通知标题和内容不能为空")
                return False
            
            # 限制推送内容长度
            if len(title) > 100 or len(body) > 500:
                logger.warning("推送通知内容长度超过限制")
                return False
            
            # 验证URL格式
            if url and not (url.startswith("http://") or url.startswith("https://") or url.startswith("/")):
                logger.warning("无效的URL格式")
                return False
            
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
            
            # 针对iOS Safari的特殊处理
            if "apple.com" in subscription["endpoint"]:
                # iOS Safari使用APNs，需要特殊处理
                logger.info("检测到iOS Safari推送订阅，使用APNs格式")
                # 确保通知格式符合APNs要求
                if "badge" in data["notification"]:
                    # iOS要求badge是数字
                    data["notification"]["badge"] = 1
            
            # 生成VAPID头信息
            headers = {
                "Content-Type": "application/json"
            }
            
            # 生成VAPID签名
            try:
                from py_vapid import Vapid02
                from urllib.parse import urlparse
                
                # 创建Vapid对象
                vapid = Vapid02()
                vapid.load_private_key(self.private_key_pem)
                
                # 提取endpoint的origin作为audience
                parsed_url = urlparse(subscription['endpoint'])
                audience = f"{parsed_url.scheme}://{parsed_url.netloc}"
                
                # 生成VAPID签名
                claims = {
                    "aud": audience,
                    "sub": "mailto:admin@example.com",
                    "exp": int(time.time()) + 3600  # 1小时后过期
                }
                
                auth_header = vapid.sign(claims)
                headers["Authorization"] = f"Bearer {auth_header['Authorization']}"
                headers["Crypto-Key"] = auth_header['Crypto-Key']
                
                logger.info(f"VAPID签名生成成功，audience: {audience}")
            except Exception as e:
                logger.warning(f"VAPID签名失败: {str(e)}")
                # 继续执行，不使用VAPID签名
                pass
            
            # 根据优先级设置不同的TTL
            ttl = 3600  # 默认1小时
            if priority == "high":
                ttl = 3600  # 高优先级保留1小时
            elif priority == "low":
                ttl = 86400  # 低优先级保留24小时
            
            headers["TTL"] = str(ttl)
            
            # 发送推送，优化超时设置
            response = requests.post(
                subscription['endpoint'],
                headers=headers,
                data=json.dumps(data),
                timeout=(3, 7)  # 连接超时3秒，读取超时7秒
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
        
        # 生成缓存键
        cache_key = f"{user.id}_{title[:50]}_{body[:100]}"
        
        # 检查缓存
        with self._lock:
            if cache_key in self._cache:
                cached_result, timestamp = self._cache[cache_key]
                # 如果缓存时间小于1分钟，直接返回缓存结果
                if time.time() - timestamp < 60:
                    logger.info("使用缓存的推送结果")
                    return cached_result
        
        # 发送通知
        result = self.send_notification(
            user.push_subscription_dict,
            title,
            body,
            url,
            priority
        )
        
        # 更新缓存
        with self._lock:
            self._cache[cache_key] = (result, time.time())
            # 清理过期缓存
            self._clean_cache()
        
        return result
    
    def _clean_cache(self):
        """清理过期缓存"""
        current_time = time.time()
        expired_keys = [key for key, (_, timestamp) in self._cache.items() if current_time - timestamp > 3600]
        for key in expired_keys:
            del self._cache[key]
        if expired_keys:
            logger.info(f"清理了 {len(expired_keys)} 个过期缓存")
    
    def send_formatted_notification(self, user, notification_data: Dict[str, Any]) -> bool:
        """
        发送格式化后的通知
        
        Args:
            user: 用户对象
            notification_data: 格式化后的通知数据（由NotificationFormatter生成）
        
        Returns:
            发送是否成功
        """
        if not user or not user.push_subscription_dict:
            logger.warning("用户未订阅推送通知")
            return False
        
        try:
            subscription = user.push_subscription_dict
            
            # 验证订阅对象
            if not subscription or "endpoint" not in subscription:
                logger.warning("无效的推送订阅对象")
                return False
            
            # 提取通知数据
            title = notification_data.get("title", "天行量化")
            body = notification_data.get("body", "您有新的消息")
            url = notification_data.get("url", "/")
            notification_type = notification_data.get("type", "system")
            
            # 构建推送数据（兼容iOS Safari和Chrome）
            data = {
                "notification": {
                    "title": title,
                    "body": body,
                    "icon": "/favicon.ico",
                    "badge": "/favicon.ico",
                    "tag": f"{notification_type}_{int(time.time())}",
                    "requireInteraction": False,
                    "renotify": True,
                    "data": {
                        "url": url,
                        "type": notification_type,
                        "timestamp": int(time.time())
                    }
                },
                # 同时提供扁平化格式
                "title": title,
                "body": body,
                "url": url,
                "type": notification_type
            }
            
            # 发送推送（复用原有的发送逻辑）
            return self._send_push_data(subscription, data)
            
        except Exception as e:
            logger.error(f"发送格式化通知失败: {str(e)}")
            return False
    
    def _send_push_data(self, subscription: Dict[str, Any], data: Dict[str, Any]) -> bool:
        """实际发送推送数据的内部方法"""
        try:
            import requests
            from py_vapid import Vapid02
            from urllib.parse import urlparse
            
            # 准备请求头
            headers = {
                "Content-Type": "application/json",
                "TTL": "3600"
            }
            
            # 生成VAPID签名
            try:
                vapid = Vapid02()
                vapid.load_private_key(self.private_key_pem)
                
                parsed_url = urlparse(subscription['endpoint'])
                audience = f"{parsed_url.scheme}://{parsed_url.netloc}"
                
                claims = {
                    "aud": audience,
                    "sub": "mailto:admin@example.com",
                    "exp": int(time.time()) + 3600
                }
                
                auth_header = vapid.sign(claims)
                headers["Authorization"] = f"Bearer {auth_header['Authorization']}"
                headers["Crypto-Key"] = auth_header['Crypto-Key']
            except Exception as e:
                logger.warning(f"VAPID签名失败: {str(e)}")
            
            # 发送推送
            response = requests.post(
                subscription['endpoint'],
                headers=headers,
                data=json.dumps(data),
                timeout=(3, 7)
            )
            
            if response.status_code == 201:
                logger.info(f"推送通知发送成功: {data.get('title', 'Unknown')}")
                return True
            else:
                logger.warning(f"推送通知发送失败: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            logger.error(f"发送推送数据异常: {str(e)}")
            return False
