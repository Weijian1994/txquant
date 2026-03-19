from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List

from app.db import get_db
from app.models.user import User
from app.models.position import Position
from app.schemas.common import ApiResponse
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.core.operation_log import get_client_ip, log_operation
from app.core.cache import cache

# 延迟导入，避免启动时失败
EXECUTOR_AVAILABLE = False
get_future_executor = None
get_stock_executor = None

router = APIRouter(prefix="/positions", tags=["positions"])


class PositionsCloseRequest(BaseModel):
    symbols: List[str]
    password: str


@router.get("", response_model=ApiResponse)
def get_positions(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 尝试从缓存获取
    cache_key = f"positions:{user.id}"
    cached_data = cache.get(cache_key)
    if cached_data:
        return ApiResponse(code=0, msg="success", data=cached_data)
    
    # 直接从数据库获取持仓，不每次同步
    # 同步操作应该在后台进行，而不是在API请求中
    rows = db.query(Position).filter(Position.user_id == user.id).order_by(Position.updated_at.desc()).all()
    data = [
        {
            "symbol": r.symbol.split('.')[1] if '.' in r.symbol else r.symbol,  # 移除交易所前缀
            "direction": r.direction.value if r.direction else "long",
            "volume": r.volume,
            "entry_price": r.entry_price,
            "current_price": r.current_price,
            "unrealized_pnl": r.unrealized_pnl,
            "market": r.market.value if r.market else "future",
            "mode": r.mode if hasattr(r, 'mode') else "sim"  # 使用数据库中存储的模式
        }
        for r in rows
    ]
    
    # 缓存5分钟
    cache.set(cache_key, data, expire=300)
    return ApiResponse(code=0, msg="success", data=data)


@router.post("/close", response_model=ApiResponse)
def close_positions(
    body: PositionsCloseRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(body.password, user.password_hash):
        return ApiResponse(code=1003, msg="密码错误", data=None)
    
    if not EXECUTOR_AVAILABLE:
        return ApiResponse(code=1005, msg="执行器不可用", data=None)
    
    # 连接执行器
    if get_future_executor:
        future_executor = get_future_executor()
        if not future_executor.connected:
            from app.models.account import FutureAccount
            future_account = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
            if future_account:
                from app.core.encrypt import decrypt_account_password
                password = decrypt_account_password(future_account.password_encrypted)
                future_executor.connect(future_account.account_id, password, is_sim=True)
    
    if get_stock_executor:
        stock_executor = get_stock_executor()
        if not stock_executor.connected:
            # 模拟连接股票账户
            stock_executor.connect("stock_account", "password", is_sim=True)
    
    results = []
    for symbol in body.symbols:
        # 获取持仓的市场类型
        # 首先尝试直接匹配
        position = db.query(Position).filter(
            Position.user_id == user.id,
            Position.symbol == symbol
        ).first()
        
        # 如果没有找到，尝试匹配带有交易所前缀的格式
        if not position:
            # 对于股票代码，尝试添加正确的交易所后缀
            if len(symbol) == 6 and symbol.isdigit():
                # 6开头的股票是上海交易所
                if symbol.startswith('6'):
                    stock_symbol = f"{symbol}.SH"
                # 0或3开头的股票是深圳交易所
                elif symbol.startswith(('0', '3')):
                    stock_symbol = f"{symbol}.SZ"
                # 8开头的股票是北交所
                elif symbol.startswith('8'):
                    stock_symbol = f"{symbol}.BJ"
                else:
                    stock_symbol = symbol
                
                position = db.query(Position).filter(
                    Position.user_id == user.id,
                    Position.symbol == stock_symbol
                ).first()
            
            # 对于期货代码，尝试添加交易所前缀
            if not position:
                from app.engine.runner import format_tqsdk_symbol
                tqsdk_symbol = format_tqsdk_symbol(symbol)
                position = db.query(Position).filter(
                    Position.user_id == user.id,
                    Position.symbol == tqsdk_symbol
                ).first()
        
        market = position.market.value if position and position.market else "future"
        order = None
        
        # 平仓时使用数据库中存储的完整符号（可能带有交易所前缀）
        close_symbol = position.symbol if position else symbol
        
        if market == "stock" and get_stock_executor:
            stock_executor = get_stock_executor()
            if stock_executor.connected:
                order = stock_executor.close_position(close_symbol)
        else:
            if get_future_executor:
                future_executor = get_future_executor()
                if future_executor.connected:
                    order = future_executor.close_position(close_symbol)
        
        results.append({
            "symbol": symbol,
            "success": order is not None,
            "order_id": order.order_id if order else None
        })
    
    # 同步数据
    try:
        if get_future_executor:
            future_executor = get_future_executor()
            if future_executor.connected:
                future_executor.sync_to_db(db)
        if get_stock_executor:
            stock_executor = get_stock_executor()
            if stock_executor.connected:
                stock_executor.sync_to_db(db)
    except Exception as e:
        print(f"同步数据失败: {e}")
    
    # 清除缓存
    cache.delete(f"positions:{user.id}")
    
    log_operation(db, user.id, "close_positions", {"symbols": body.symbols, "results": results}, get_client_ip(request))
    return ApiResponse(code=0, msg="success", data={"results": results})
