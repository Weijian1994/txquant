from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from app.db import get_db
from app.models.user import User
from app.api.auth import get_current_user
from app.services.push_service import PushService
import logging
import os

logger = logging.getLogger(__name__)
router = APIRouter()

# 初始化推送服务
push_service = None

def get_push_service():
    """获取推送服务实例（单例模式）"""
    global push_service
    if push_service is None:
        # 读取VAPID私钥
        try:
            with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "vapid_keys.txt"), "r") as f:
                content = f.read()
                private_key_start = content.find("-----BEGIN PRIVATE KEY-----")
                private_key_end = content.find("-----END PRIVATE KEY-----")
                if private_key_start != -1 and private_key_end != -1:
                    private_key_pem = content[private_key_start:private_key_end + 26]
                    push_service = PushService(private_key_pem)
                    logger.info("推送服务初始化成功")
                else:
                    logger.error("未找到VAPID私钥")
        except Exception as e:
            logger.error(f"初始化推送服务失败: {str(e)}")
    return push_service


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


@router.post("/subscribe")
def subscribe_to_push(
    request: SubscriptionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """订阅推送通知"""
    try:
        # 验证订阅对象
        if not request.subscription or not request.subscription.endpoint:
            raise HTTPException(status_code=400, detail="无效的订阅对象")
        
        # 保存订阅信息到用户记录
        current_user.push_subscription = request.subscription.dict()
        db.commit()
        
        logger.info(f"用户 {current_user.id} 订阅推送通知成功")
        return {"message": "订阅成功", "status": "success"}
    except Exception as e:
        db.rollback()
        logger.error(f"用户 {current_user.id} 订阅推送通知失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"订阅失败: {str(e)}")


@router.post("/unsubscribe")
def unsubscribe_from_push(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """取消订阅推送通知"""
    try:
        # 清除用户的订阅信息
        current_user.push_subscription = None
        db.commit()
        
        logger.info(f"用户 {current_user.id} 取消订阅推送通知成功")
        return {"message": "取消订阅成功", "status": "success"}
    except Exception as e:
        db.rollback()
        logger.error(f"用户 {current_user.id} 取消订阅推送通知失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"取消订阅失败: {str(e)}")


@router.get("/status")
def get_subscription_status(
    current_user: User = Depends(get_current_user)
):
    """获取推送订阅状态"""
    try:
        is_subscribed = bool(current_user.push_subscription_dict)
        return {
            "isSubscribed": is_subscribed,
            "subscription": current_user.push_subscription_dict if is_subscribed else None
        }
    except Exception as e:
        logger.error(f"获取用户 {current_user.id} 订阅状态失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取状态失败: {str(e)}")


@router.post("/notification-settings")
def update_notification_settings(
    settings: NotificationSettings,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """更新通知设置"""
    try:
        # 保存通知设置
        current_user.notification_settings = settings.dict()
        db.commit()
        
        # 如果启用了通知，发送一条测试通知
        if settings.enabled and current_user.push_subscription_dict:
            service = get_push_service()
            if service:
                service.send_notification(
                    current_user.push_subscription_dict,
                    "通知设置已更新",
                    "您已成功更新通知设置",
                    "/settings"
                )
        
        logger.info(f"用户 {current_user.id} 更新通知设置成功")
        return {"message": "设置已更新", "status": "success"}
    except Exception as e:
        db.rollback()
        logger.error(f"用户 {current_user.id} 更新通知设置失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")


@router.get("/vapid-public-key")
def get_vapid_public_key():
    """获取VAPID公钥 - 返回Base64URL格式"""
    try:
        import os
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.backends import default_backend
        
        # 从文件读取VAPID私钥
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "vapid_keys.txt"), "r") as f:
            content = f.read()
            private_key_start = content.find("-----BEGIN PRIVATE KEY-----")
            private_key_end = content.find("-----END PRIVATE KEY-----")
            if private_key_start != -1 and private_key_end != -1:
                private_key_pem = content[private_key_start:private_key_end + 26]
                
                # 加载私钥以获取公钥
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
                import base64
                public_key_base64url = base64.urlsafe_b64encode(public_bytes).decode('utf-8').rstrip('=')
                
                return {"publicKey": public_key_base64url}
            else:
                raise HTTPException(status_code=500, detail="未找到VAPID私钥")
    except Exception as e:
        logger.error(f"获取VAPID公钥失败: {str(e)}")
        raise HTTPException(status_code=500, detail=f"获取公钥失败: {str(e)}")