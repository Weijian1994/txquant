from pydantic import BaseModel, Field, field_validator
from typing import Optional
import re


class FutureAccountResponse(BaseModel):
    account_id: str
    future_company: Optional[str] = None
    ctp_app_id: Optional[str] = None
    ctp_auth_code: Optional[str] = None
    mode: str


class FutureAccountPutRequest(BaseModel):
    account_id: str = Field(..., description="期货公司资金账号")
    password: str = Field(..., min_length=6, description="快期交易密码，长度至少6位")
    future_company: Optional[str] = Field(None, description="期货公司名称，TQSDK格式如：H徽商期货")
    ctp_app_id: Optional[str] = None
    ctp_auth_code: Optional[str] = None
    mode: str = Field(default="sim", pattern="^(sim|real)$", description="交易模式，sim为模拟，real为实盘")
    login_pwd: str = Field(..., description="系统登录密码")
    
    @field_validator('account_id')
    @classmethod
    def validate_future_account_id(cls, v):
        # 验证账号不为空
        if not v:
            raise ValueError('账号不能为空')
        # 验证资金账号格式（数字）
        pattern = r'^\d+$'
        if not re.match(pattern, v):
            raise ValueError('资金账号格式错误，应为数字')
        return v


class FutureAccountTestRequest(BaseModel):
    account_id: str = Field(..., description="快期账号")
    password: str = Field(..., min_length=6, description="快期交易密码，长度至少6位")
    future_company: Optional[str] = Field(None, description="期货公司名称，TQSDK格式如：H徽商期货")
    mode: str = Field(default="sim", pattern="^(sim|real)$", description="交易模式，sim为模拟，real为实盘")
    ctp_app_id: Optional[str] = Field(None, description="CTP App ID")
    ctp_auth_code: Optional[str] = Field(None, description="Auth Code")
    
    @field_validator('account_id')
    @classmethod
    def validate_future_account_id(cls, v):
        # 验证账号不为空
        if not v:
            raise ValueError('账号不能为空')
        # 验证资金账号格式（数字）
        pattern = r'^\d+$'
        if not re.match(pattern, v):
            raise ValueError('资金账号格式错误，应为数字')
        return v


class StockAccountResponse(BaseModel):
    account_id: str
    broker_id: Optional[str] = None
    mode: str


class StockAccountPutRequest(BaseModel):
    account_id: str = Field(..., description="6位数字的股票代码，如600000")
    password: str = Field(..., min_length=6, description="股票交易密码，长度至少6位")
    broker_id: Optional[str] = None
    mode: str = Field(default="sim", pattern="^(sim|real)$", description="交易模式，sim为模拟，real为实盘")
    login_pwd: str = Field(..., description="系统登录密码")
    
    @field_validator('account_id')
    @classmethod
    def validate_stock_account_id(cls, v):
        # 验证数字资金账号
        pattern = r'^\d+$'
        if not re.match(pattern, v):
            raise ValueError('资金账号格式错误，应为数字')
        return v


class StockAccountTestRequest(BaseModel):
    account_id: str = Field(..., description="6位数字的股票代码，如600000")
    password: str = Field(..., min_length=6, description="股票交易密码，长度至少6位")
    broker_id: Optional[str] = Field(default="720200", description="券商代码，默认国金证券720200")
    
    @field_validator('account_id')
    @classmethod
    def validate_stock_account_id(cls, v):
        # 验证数字资金账号
        pattern = r'^\d+$'
        if not re.match(pattern, v):
            raise ValueError('资金账号格式错误，应为数字')
        return v
