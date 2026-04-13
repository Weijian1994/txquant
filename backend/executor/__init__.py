"""
执行器模块：提供不同市场的交易执行功能。
"""

__all__ = ["get_future_executor", "get_stock_executor"]

# 延迟导入，避免启动时失败
try:
    from .future_executor import get_executor as get_future_executor
except Exception as e:
    print(f"[ERROR] 导入FutureExecutor失败: {e}")
    get_future_executor = None

try:
    from .stock_executor import get_stock_executor
except Exception as e:
    print(f"[ERROR] 导入StockExecutor失败: {e}")
    get_stock_executor = None
