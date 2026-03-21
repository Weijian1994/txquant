"""
错误处理模块：负责统一处理系统中的各种错误。
"""
import logging
from typing import Dict, Any, Optional, Type
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)


class CustomError(Exception):
    """自定义错误基类"""
    def __init__(self, message: str, code: int = 500, details: Optional[Dict[str, Any]] = None):
        """初始化自定义错误
        
        Args:
            message: 错误信息
            code: 错误代码
            details: 错误详情
        """
        self.message = message
        self.code = code
        self.details = details
        super().__init__(self.message)


class TradingError(CustomError):
    """交易错误"""
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, code=400, details=details)


class RiskError(CustomError):
    """风控错误"""
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, code=403, details=details)


class SystemError(CustomError):
    """系统错误"""
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, code=500, details=details)


class ValidationError(CustomError):
    """验证错误"""
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message, code=422, details=details)


def handle_error(error: Exception) -> HTTPException:
    """处理错误
    
    Args:
        error: 错误对象
        
    Returns:
        HTTPException: HTTP异常
    """
    if isinstance(error, CustomError):
        # 处理自定义错误
        logger.error(f"[ERROR] {error.__class__.__name__}: {error.message}", extra={"details": error.details})
        return HTTPException(
            status_code=error.code,
            detail={
                "message": error.message,
                "details": error.details,
            }
        )
    elif isinstance(error, HTTPException):
        # 处理FastAPI内置错误
        logger.error(f"[ERROR] HTTPException: {error.detail}")
        return error
    else:
        # 处理其他错误
        logger.error(f"[ERROR] Unexpected error: {str(error)}", exc_info=True)
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )

def log_error(error: Exception, context: Optional[Dict[str, Any]] = None):
    """记录错误
    
    Args:
        error: 错误对象
        context: 错误上下文
    """
    if context:
        logger.error(f"[ERROR] {str(error)}", extra={"context": context}, exc_info=True)
    else:
        logger.error(f"[ERROR] {str(error)}", exc_info=True)

def log_info(message: str, context: Optional[Dict[str, Any]] = None):
    """记录信息
    
    Args:
        message: 信息内容
        context: 信息上下文
    """
    if context:
        logger.info(message, extra={"context": context})
    else:
        logger.info(message)

def log_warning(message: str, context: Optional[Dict[str, Any]] = None):
    """记录警告
    
    Args:
        message: 警告内容
        context: 警告上下文
    """
    if context:
        logger.warning(message, extra={"context": context})
    else:
        logger.warning(message)
