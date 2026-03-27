"""简化的推送通知API - 用于测试"""

from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import logging
import os
import base64
import time
from datetime import datetime, timedelta
from app.schemas.common import ApiResponse

# 频率限制存储
rate_limits: Dict[str, Dict[str, Any]] = {}
# 频率限制配置（每分钟最多发送通知数）
RATE_LIMIT_PER_MINUTE = 10

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/push")


def check_rate_limit(request: Request):
    """检查频率限制"""
    # 获取客户端IP
    client_ip = request.client.host if request.client else "unknown"
    
    # 检查频率限制
    current_time = datetime.now()
    if client_ip in rate_limits:
        last_request = rate_limits[client_ip].get("last_request")
        count = rate_limits[client_ip].get("count", 0)
        
        # 重置计数（如果超过1分钟）
        if last_request and (current_time - last_request).total_seconds() > 60:
            rate_limits[client_ip] = {
                "last_request": current_time,
                "count": 1
            }
        else:
            # 检查是否超过限制
            if count >= RATE_LIMIT_PER_MINUTE:
                raise HTTPException(
                    status_code=429,
                    detail="请求过于频繁，请稍后再试"
                )
            # 更新计数
            rate_limits[client_ip]["last_request"] = current_time
            rate_limits[client_ip]["count"] = count + 1
    else:
        # 初始化频率限制
        rate_limits[client_ip] = {
            "last_request": current_time,
            "count": 1
        }
    
    return True


class PushSubscription(BaseModel):
    """推送订阅模型"""
    endpoint: str
    keys: dict
    expirationTime: Optional[int] = None


class SubscriptionRequest(BaseModel):
    """订阅请求模型"""
    subscription: PushSubscription


class NotificationSettings(BaseModel):
    """通知设置模型"""
    enabled: bool
    tradeExecution: bool = True
    profitLoss: bool = True


# 存储订阅信息和通知设置
subscriptions = {}
notification_settings = {
    "enabled": False,
    "tradeExecution": True,
    "profitLoss": True
}

# 通知设置存储文件
settings_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "notification_settings.json")

# 加载通知设置
def load_notification_settings():
    """从文件加载通知设置"""
    global notification_settings
    try:
        if os.path.exists(settings_file):
            with open(settings_file, "r", encoding="utf-8") as f:
                import json
                loaded_settings = json.load(f)
                notification_settings.update(loaded_settings)
                logger.info(f"通知设置加载成功: {notification_settings}")
    except Exception as e:
        logger.error(f"加载通知设置失败: {str(e)}")

# 保存通知设置
def save_notification_settings():
    """将通知设置保存到文件"""
    try:
        import json
        with open(settings_file, "w", encoding="utf-8") as f:
            json.dump(notification_settings, f, ensure_ascii=False, indent=2)
        logger.info(f"通知设置保存成功: {notification_settings}")
    except Exception as e:
        logger.error(f"保存通知设置失败: {str(e)}")

# 初始化加载通知设置
load_notification_settings()


@router.post("/subscribe", response_model=ApiResponse)
def subscribe_to_push(request_data: SubscriptionRequest, request: Request, rate_limit=Depends(check_rate_limit)):
    """订阅推送通知"""
    try:
        # 验证订阅信息
        if not request_data.subscription or not request_data.subscription.endpoint:
            raise HTTPException(status_code=400, detail="无效的订阅信息")
        
        # 保存订阅信息
        subscription_id = request_data.subscription.endpoint[-20:]  # 使用endpoint的最后20位作为ID
        subscriptions[subscription_id] = request_data.subscription.dict()
        
        logger.info(f"订阅成功: {subscription_id}")
        return ApiResponse(code=0, msg="订阅成功", data={"id": subscription_id})
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"订阅失败: {str(e)}")
        return ApiResponse(code=500, msg=f"订阅失败: {str(e)}")


@router.post("/unsubscribe", response_model=ApiResponse)
def unsubscribe_from_push(request: Request, rate_limit=Depends(check_rate_limit)):
    """取消订阅推送通知"""
    try:
        # 清除所有订阅信息
        subscriptions.clear()
        logger.info("所有订阅已取消")
        return ApiResponse(code=0, msg="取消订阅成功")
    except Exception as e:
        logger.error(f"取消订阅失败: {str(e)}")
        return ApiResponse(code=500, msg=f"取消订阅失败: {str(e)}")


@router.get("/status", response_model=ApiResponse)
def get_subscription_status():
    """获取推送订阅状态"""
    try:
        return ApiResponse(code=0, msg="success", data={
            "isSubscribed": len(subscriptions) > 0,
            "subscriptionCount": len(subscriptions),
            "notification_settings": notification_settings
        })
    except Exception as e:
        logger.error(f"获取状态失败: {str(e)}")
        return ApiResponse(code=500, msg=f"获取状态失败: {str(e)}")


@router.post("/notification-settings", response_model=ApiResponse)
def update_notification_settings(settings: NotificationSettings, request: Request, rate_limit=Depends(check_rate_limit)):
    """更新通知设置"""
    try:
        # 更新通知设置
        global notification_settings
        notification_settings = {
            "enabled": settings.enabled,
            "tradeExecution": settings.tradeExecution,
            "profitLoss": settings.profitLoss
        }
        # 保存到文件
        save_notification_settings()
        logger.info(f"通知设置已更新: {notification_settings}")
        return ApiResponse(code=0, msg="设置已更新", data=notification_settings)
    except Exception as e:
        logger.error(f"更新设置失败: {str(e)}")
        return ApiResponse(code=500, msg=f"更新失败: {str(e)}")


@router.get("/vapid-public-key", response_model=ApiResponse)
def get_vapid_public_key():
    """获取VAPID公钥 - 返回Base64URL格式"""
    try:
        # 从文件读取VAPID私钥
        vapid_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "vapid_keys.txt")
        
        # 如果密钥文件不存在，自动生成
        if not os.path.exists(vapid_file):
            logger.info("VAPID密钥文件不存在，正在生成...")
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.backends import default_backend
            from cryptography.hazmat.primitives.asymmetric import ec
            
            # 生成新的EC私钥
            private_key = ec.generate_private_key(
                ec.SECP256R1(),
                backend=default_backend()
            )
            
            # 导出私钥为PEM格式
            private_key_pem = private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption()
            )
            
            # 导出公钥为PEM格式
            public_key = private_key.public_key()
            public_key_pem = public_key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo
            )
            
            # 写入文件
            with open(vapid_file, "w") as f:
                f.write(private_key_pem.decode('utf-8'))
                f.write("\n")
                f.write(public_key_pem.decode('utf-8'))
            
            logger.info("VAPID密钥生成成功")
        
        with open(vapid_file, "r") as f:
            content = f.read()
            
            private_key_start = content.find("-----BEGIN EC PRIVATE KEY-----")
            end_tag = "-----END EC PRIVATE KEY-----"
            private_key_end = content.find(end_tag)
            
            # 如果没找到EC私钥，尝试查找普通私钥格式
            if private_key_start == -1 or private_key_end == -1:
                private_key_start = content.find("-----BEGIN PRIVATE KEY-----")
                end_tag = "-----END PRIVATE KEY-----"
                private_key_end = content.find(end_tag)
            
            if private_key_start == -1 or private_key_end == -1:
                return ApiResponse(code=500, msg="未找到VAPID私钥")
            
            private_key_pem = content[private_key_start : private_key_end + len(end_tag)]
            
            # 加载私钥以获取公钥
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.backends import default_backend
            from cryptography.hazmat.primitives.asymmetric import ec
            
            private_key = serialization.load_pem_private_key(
                private_key_pem.encode(),
                password=None,
                backend=default_backend()
            )
            public_key = private_key.public_key()
            
            # 获取公钥的原始字节（未压缩格式）
            public_bytes = public_key.public_bytes(
                encoding=serialization.Encoding.X962,
                format=serialization.PublicFormat.UncompressedPoint
            )
            
            # 转换为Base64URL格式（Web Push标准）
            public_key_base64url = base64.urlsafe_b64encode(public_bytes).decode('utf-8').rstrip('=')
            
            return ApiResponse(code=0, msg="success", data={"publicKey": public_key_base64url})
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取VAPID公钥失败: {str(e)}")
        return ApiResponse(code=500, msg=f"获取公钥失败: {str(e)}")


class PushNotification(BaseModel):
    """推送通知模型"""
    title: str
    body: str
    url: str = "/"


@router.post("/send", response_model=ApiResponse)
async def send_push_notification(notification: PushNotification, request: Request, rate_limit=Depends(check_rate_limit)):
    """发送推送通知"""
    try:
        if not subscriptions:
            return ApiResponse(code=1, msg="没有活跃的订阅", data=None)
        
        # 从文件读取VAPID私钥
        vapid_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "vapid_keys.txt")
        
        if not os.path.exists(vapid_file):
            return ApiResponse(code=500, msg="VAPID密钥文件不存在")
        
        with open(vapid_file, "r") as f:
            content = f.read()
            
            private_key_start = content.find("-----BEGIN EC PRIVATE KEY-----")
            end_tag = "-----END EC PRIVATE KEY-----"
            private_key_end = content.find(end_tag)
            
            # 如果没找到EC私钥，尝试查找普通私钥格式
            if private_key_start == -1 or private_key_end == -1:
                private_key_start = content.find("-----BEGIN PRIVATE KEY-----")
                end_tag = "-----END PRIVATE KEY-----"
                private_key_end = content.find(end_tag)
            
            if private_key_start == -1 or private_key_end == -1:
                return ApiResponse(code=500, msg="未找到VAPID私钥")
            
            private_key_pem = content[private_key_start : private_key_end + len(end_tag)]
        
        # 构建通知payload，适配iOS Safari
        # iOS Safari 16.4+ 支持Web Push API，但需要特定的payload格式
        notification_payload = {
            "title": notification.title,
            "body": notification.body,
            "url": notification.url,
            "icon": "/favicon.ico",
            "badge": "/favicon.ico",
            "data": {
                "url": notification.url
            }
        }
        
        # 发送通知到所有订阅
        import webpush
        success_count = 0
        error_count = 0
        
        for subscription_id, subscription_data in subscriptions.items():
            try:
                # 发送推送通知
                webpush.send_notification(
                    subscription_data,
                    json.dumps(notification_payload),
                    vapid_private_key=private_key_pem,
                    vapid_claims={
                        "sub": "mailto:support@txquant.xyz"  # 联系邮箱
                    }
                )
                success_count += 1
                logger.info(f"通知发送成功到订阅: {subscription_id}")
            except Exception as e:
                error_count += 1
                logger.error(f"通知发送失败到订阅 {subscription_id}: {str(e)}")
        
        return ApiResponse(code=0, msg="通知发送完成", data={
            "success_count": success_count,
            "error_count": error_count
        })
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"发送通知失败: {str(e)}")
        return ApiResponse(code=500, msg=f"发送通知失败: {str(e)}")


# 导入json模块
import json
