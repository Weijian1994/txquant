"""简化的推送通知API - 用于测试"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import logging
import os
import base64

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/push")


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
    types: List[str]


# 存储订阅信息（内存存储，仅用于测试）
subscriptions = {}


@router.post("/subscribe")
def subscribe_to_push(request: SubscriptionRequest):
    """订阅推送通知"""
    try:
        # 保存订阅信息
        subscription_id = request.subscription.endpoint[-20:]  # 使用endpoint的最后20位作为ID
        subscriptions[subscription_id] = request.subscription.dict()
        
        logger.info(f"订阅成功: {subscription_id}")
        return {"message": "订阅成功", "status": "success", "id": subscription_id}
    except Exception as e:
        logger.error(f"订阅失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"订阅失败: {str(e)}")


@router.post("/unsubscribe")
def unsubscribe_from_push():
    """取消订阅推送通知"""
    try:
        # 清除订阅信息
        return {"message": "取消订阅成功", "status": "success"}
    except Exception as e:
        logger.error(f"取消订阅失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"取消订阅失败: {str(e)}")


@router.get("/status")
def get_subscription_status():
    """获取推送订阅状态"""
    try:
        return {
            "isSubscribed": len(subscriptions) > 0,
            "subscriptionCount": len(subscriptions)
        }
    except Exception as e:
        logger.error(f"获取状态失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取状态失败: {str(e)}")


@router.post("/notification-settings")
def update_notification_settings(settings: NotificationSettings):
    """更新通知设置"""
    try:
        return {"message": "设置已更新", "status": "success", "enabled": settings.enabled}
    except Exception as e:
        logger.error(f"更新设置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.get("/vapid-public-key")
def get_vapid_public_key():
    """获取VAPID公钥 - 返回Base64URL格式"""
    try:
        # 从文件读取VAPID私钥
        vapid_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "vapid_keys.txt")
        
        if not os.path.exists(vapid_file):
            raise HTTPException(status_code=500, detail="VAPID密钥文件不存在")
        
        with open(vapid_file, "r") as f:
            content = f.read()
            private_key_start = content.find("-----BEGIN PRIVATE KEY-----")
            private_key_end = content.find("-----END PRIVATE KEY-----")
            
            if private_key_start == -1 or private_key_end == -1:
                raise HTTPException(status_code=500, detail="未找到VAPID私钥")
            
            private_key_pem = content[private_key_start:private_key_end + 26]
            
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
            
            return {"publicKey": public_key_base64url}
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取VAPID公钥失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取公钥失败: {str(e)}")
