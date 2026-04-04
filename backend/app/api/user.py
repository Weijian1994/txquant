import os
import uuid
import logging
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import UsernamePutRequest
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.config import settings
from app.core.operation_log import get_client_ip, log_operation

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/user", tags=["user"])

# 允许的头像文件类型
ALLOWED_AVATAR_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
# 头像文件大小限制 (2MB)
MAX_AVATAR_SIZE = 2 * 1024 * 1024


@router.get("/me", response_model=ApiResponse)
def get_me(user: User = Depends(get_current_user)):
    logger.debug(f"Getting user info for user {user.id}")
    return ApiResponse(
        code=0,
        msg="success",
        data={"username": user.username or "", "avatar": user.avatar or None},
    )


@router.post("/avatar", response_model=ApiResponse)
async def post_avatar(
    file: UploadFile = File(...),
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Uploading avatar for user {user.id}")
    # 1. 检查文件扩展名
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_AVATAR_EXTENSIONS:
        logger.warning(f"Unsupported file format for avatar: {ext}")
        return ApiResponse(code=400, msg=f"不支持的文件格式: {ext}", data=None)

    # 2. 检查文件大小
    content = await file.read()
    if len(content) > MAX_AVATAR_SIZE:
        logger.warning(f"File size exceeds limit for avatar: {len(content)} bytes")
        return ApiResponse(code=400, msg="文件大小超过限制 (2MB)", data=None)

    # 3. 使用 UUID 生成安全的文件名
    filename = f"avatar_{user.id}_{uuid.uuid4().hex}{ext}"
    path = os.path.join(settings.upload_dir, filename)

    # 4. 保存文件
    try:
        with open(path, "wb") as f:
            f.write(content)
        logger.debug(f"Avatar saved to {path}")
    except Exception as e:
        logger.error(f"Failed to save avatar: {e}")
        return ApiResponse(code=500, msg="保存失败", data=None)

    # 5. 删除旧头像（如果存在）
    if user.avatar and user.avatar.startswith("/uploads/"):
        old_filename = user.avatar.replace("/uploads/", "")
        old_path = os.path.join(settings.upload_dir, old_filename)
        if os.path.exists(old_path) and old_path != path:
            try:
                os.remove(old_path)
                logger.debug(f"Old avatar deleted: {old_path}")
            except Exception as e:
                logger.warning(f"Failed to delete old avatar: {e}")

    user.avatar = f"/uploads/{filename}"
    db.commit()
    db.refresh(user)
    
    # 记录操作日志
    if request:
        log_operation(db, user.id, "update_avatar", {}, get_client_ip(request))
    
    logger.debug(f"Avatar updated for user {user.id}")
    return ApiResponse(code=0, msg="success", data={"avatar": user.avatar})


@router.put("/username", response_model=ApiResponse)
def put_username(
    body: UsernamePutRequest,
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Updating username for user {user.id}")
    if not verify_password(body.password, user.password_hash):
        logger.warning(f"Password verification failed for user {user.id}")
        return ApiResponse(code=1003, msg="密码错误", data=None)
    
    old_username = user.username
    user.username = body.username
    db.commit()
    
    # 记录操作日志
    if request:
        log_operation(db, user.id, "update_username", {"old_username": old_username, "new_username": body.username}, get_client_ip(request))
    
    logger.debug(f"Username updated for user {user.id}: {old_username} -> {body.username}")
    return ApiResponse(code=0, msg="success")
