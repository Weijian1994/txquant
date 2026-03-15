from pydantic import BaseModel, Field


class UsernamePutRequest(BaseModel):
    username: str = Field(..., min_length=4, max_length=20)
    password: str


class PasswordPutRequest(BaseModel):
    old_pwd: str
    new_pwd: str = Field(..., min_length=6, max_length=20)
    password: str  # 当前登录密码验证
