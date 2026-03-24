from typing import Any, List, Optional
from pydantic import BaseModel, Field


class SymbolRiskConfig(BaseModel):
    max_position: Optional[int] = Field(None, ge=1, le=100)
    stop_loss: Optional[float] = Field(None, ge=0.1, le=50)
    take_profit: Optional[float] = Field(None, ge=0.1, le=100)
    max_trades_per_day: Optional[int] = Field(None, ge=1, le=100)


class RiskConfig(BaseModel):
    max_position_stock: int = Field(10, ge=1, le=100)
    max_position_future: int = Field(10, ge=1, le=100)
    daily_loss_limit: float = Field(5000, ge=0)


class SymbolConfig(BaseModel):
    code: str
    market: str = "future"
    liquidity: float = Field(1.0, ge=0.1, le=2.0)
    trend: float = Field(1.0, ge=0.1, le=2.0)
    volatility: float = Field(1.0, ge=0.1, le=2.0)
    enabled: bool = True
    mode: str = "sim"
    risk: Optional[SymbolRiskConfig] = None


class StrategyConfig(BaseModel):
    symbols: List[SymbolConfig] = []
    risk: RiskConfig = Field(default_factory=RiskConfig)


class StrategiesPutRequest(BaseModel):
    config: StrategyConfig
    password: str


class StrategiesStartRequest(BaseModel):
    password: str
