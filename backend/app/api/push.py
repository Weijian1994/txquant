"""推送通知相关API"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db import get_db
from app.models.user import User
from app.core.deps import get_current_user
import json

router = APIRouter(prefix="/api/push", tags=["push"])

@router.post("/subscribe")
def subscribe_push(subscription: dict, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """订阅推送通知"""
    try:
        # 存储用户的推送订阅信息
        current_user.push_subscription_dict = subscription
        db.commit()
        return {"status": "success", "message": "推送订阅成功"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"订阅失败: {str(e)}")

@router.post("/unsubscribe")
def unsubscribe_push(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """取消推送通知订阅"""
    try:
        # 清除用户的推送订阅信息
        current_user.push_subscription_dict = None
        db.commit()
        return {"status": "success", "message": "推送订阅已取消"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"取消订阅失败: {str(e)}")

@router.get("/status")
def get_push_status(current_user: User = Depends(get_current_user)):
    """获取推送通知状态"""
    return {
        "status": "success",
        "subscribed": current_user.push_subscription_dict is not None,
        "subscription": current_user.push_subscription_dict,
        "notification_settings": current_user.notification_settings_dict
    }

@router.post("/notification-settings")
def update_notification_settings(settings: dict, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """更新通知设置"""
    try:
        # 存储用户的通知设置
        current_user.notification_settings_dict = settings
        db.commit()
        return {"status": "success", "message": "通知设置已更新"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"更新失败: {str(e)}")
