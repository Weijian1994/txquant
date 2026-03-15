# 期货模拟执行器（封装 TQSDK TqKq）
# 实现见设计文档：登录快期、下单/撤单、查资金与持仓，同步到 Position/Order 表。

from .future_executor import FutureExecutor, get_executor

__all__ = ['FutureExecutor', 'get_executor']

