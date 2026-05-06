from pydantic import BaseModel, Field
from typing import Optional


class FutureOrderCreateRequest(BaseModel):
    symbol: str = Field(..., description="合约代码，支持 rb2401 或 SHFE.rb2401")
    direction: str = Field(..., pattern="^(BUY|SELL)$", description="买卖方向：BUY/SELL")
    offset: str = Field(..., description="开平方向：OPEN/CLOSE/CLOSETODAY (也兼容 CLOSE_TODAY/CLOSE_YESTERDAY)")
    volume: int = Field(..., gt=0, description="下单手数")
    limit_price: Optional[float] = Field(None, ge=0, description="限价，0或None表示市价")

