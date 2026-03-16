"""
执行器模块：提供不同市场的交易执行功能。
"""
from .future_executor import get_executor as get_future_executor
from .stock_executor import get_stock_executor

__all__ = ["get_future_executor", "get_stock_executor"]
