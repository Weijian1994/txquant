from pydantic import BaseModel
from typing import Optional


class FutureAccountResponse(BaseModel):
    account_id: str
    ctp_app_id: Optional[str] = None
    ctp_auth_code: Optional[str] = None
    mode: str


class FutureAccountPutRequest(BaseModel):
    account_id: str
    password: str  # 快期交易密码
    ctp_app_id: Optional[str] = None
    ctp_auth_code: Optional[str] = None
    mode: str = "sim"
    login_pwd: str  # 系统登录密码


class FutureAccountTestRequest(BaseModel):
    account_id: str
    password: str


class StockAccountResponse(BaseModel):
    account_id: str
    broker_id: Optional[str] = None
    mode: str


class StockAccountPutRequest(BaseModel):
    account_id: str
    password: str  # 股票交易密码
    broker_id: Optional[str] = None
    mode: str = "sim"
    login_pwd: str  # 系统登录密码


class StockAccountTestRequest(BaseModel):
    account_id: str
    password: str
