import os
import shutil
from fastapi import APIRouter, Depends, UploadFile, File
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import UsernamePutRequest, PasswordPutRequest
from app.core.deps import get_current_user
from app.core.security import verify_password, get_password_hash
from app.config import settings

router = APIRouter(prefix="/user", tags=["user"])

os.makedirs(settings.upload_dir, exist_ok=True)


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
    path = os.path.join(settings.upload_dir, f"avatar_{user.id}_{file.filename or 'img'}")
    with open(path, "wb") as f:
        content = await file.read()
        f.write(content)
    user.avatar = f"/uploads/{os.path.basename(path)}"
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
