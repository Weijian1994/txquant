from pydantic import BaseModel
from typing import Optional


class FutureAccountResponse(BaseModel):
    account_id: str
    mode: str


class FutureAccountPutRequest(BaseModel):
    account_id: str
    password: str  # 快期交易密码
    mode: str = "sim"
    login_pwd: str  # 系统登录密码


class FutureAccountTestRequest(BaseModel):
    account_id: str
    password: str
