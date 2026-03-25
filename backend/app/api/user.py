import os
import uuid
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import UsernamePutRequest
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.config import settings

router = APIRouter(prefix="/user", tags=["user"])

# 允许的头像文件类型
ALLOWED_AVATAR_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
# 头像文件大小限制 (2MB)
MAX_AVATAR_SIZE = 2 * 1024 * 1024


@router.get("/me", response_model=ApiResponse)
def get_me(user: User = Depends(get_current_user)):
    return ApiResponse(
        code=0,
        msg="success",
        data={"username": user.username or "", "avatar": user.avatar or None},
    )


@router.post("/avatar", response_model=ApiResponse)
async def post_avatar(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 1. 检查文件扩展名
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_AVATAR_EXTENSIONS:
        return ApiResponse(code=400, msg=f"不支持的文件格式: {ext}", data=None)

    # 2. 检查文件大小
    content = await file.read()
    if len(content) > MAX_AVATAR_SIZE:
        return ApiResponse(code=400, msg="文件大小超过限制 (2MB)", data=None)

    # 3. 使用 UUID 生成安全的文件名
    filename = f"avatar_{user.id}_{uuid.uuid4().hex}{ext}"
    path = os.path.join(settings.upload_dir, filename)

    # 4. 保存文件
    with open(path, "wb") as f:
        f.write(content)

    # 5. 删除旧头像（如果存在）
    if user.avatar and user.avatar.startswith("/uploads/"):
        old_filename = user.avatar.replace("/uploads/", "")
        old_path = os.path.join(settings.upload_dir, old_filename)
        if os.path.exists(old_path) and old_path != path:
            try:
                os.remove(old_path)
            except Exception:
                pass

    user.avatar = f"/uploads/{filename}"
    db.commit()
    db.refresh(user)
    return ApiResponse(code=0, msg="success", data={"avatar": user.avatar})


@router.put("/username", response_model=ApiResponse)
def put_username(
    body: UsernamePutRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(body.password, user.password_hash):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    user.username = body.username
    db.commit()
    return ApiResponse(code=0, msg="success")
