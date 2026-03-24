
from abc import ABC, abstractmethod
import pandas as pd
from typing import List, Dict, Any
from dataclasses import dataclass
from datetime import datetime

@dataclass
class TradingSignal:
    symbol: str
    direction: str  # 'BUY', 'SELL', 'CLOSE'
    price: float
    timestamp: datetime
    reason: str
    confidence: float = 1.0

class BaseStrategy(ABC):
    """策略基类"""
    
    @abstractmethod
    def generate_signals(self, df: pd.DataFrame, symbol: str) -> List[TradingSignal]:
        """
        生成交易信号
        :param df: 行情数据
        :param symbol: 标的代码
        :return: 信号列表
        """
        pass
    
    @abstractmethod
    def optimize_params(self, df: pd.DataFrame, **kwargs) -> Dict[str, Any]:
        """
        参数优化
        :param df: 训练数据
        :return: 最优参数字典
        """
        pass
