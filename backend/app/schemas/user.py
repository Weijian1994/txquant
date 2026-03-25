from pydantic import BaseModel, Field


class UsernamePutRequest(BaseModel):
    username: str = Field(..., min_length=4, max_length=20)
    password: str


class PasswordPutRequest(BaseModel):
    old_pwd: str = Field(..., description="原密码")
    new_pwd: str = Field(..., min_length=6, max_length=20, description="新密码")
