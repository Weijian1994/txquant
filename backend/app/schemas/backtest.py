from datetime import date
from typing import List, Optional, Any
from pydantic import BaseModel, Field


class BacktestPostRequest(BaseModel):
    symbols: List[str]
    start_date: str  # YYYY-MM-DD
    end_date: str
    initial_capital: float = Field(100000, ge=1000)
    password: str
    account_id: str = ""
    account_password: str = ""


class BacktestTaskResponse(BaseModel):
    task_id: int
    status: Optional[str] = None
    result_file: Optional[str] = None
    stats: Optional[Any] = None
