from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional

from sqlalchemy import text
from app.db import get_db
from app.models.user import User
from app.models.position import Position
from app.models.account import FutureAccount
from app.schemas.common import ApiResponse
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.core.operation_log import get_client_ip, log_operation
from app.core.cache import cache
from app.config import settings
import logging
import time

logger = logging.getLogger(__name__)





# 延迟导入，避免启动时失败
EXECUTOR_AVAILABLE = True

# 尝试导入执行器
try:
    from executor import get_future_executor
    EXECUTOR_AVAILABLE = True
except Exception as e:
    logger.warning(f"执行器导入失败: {e}")
    EXECUTOR_AVAILABLE = False

router = APIRouter(prefix="/positions", tags=["positions"])


class PositionsCloseRequest(BaseModel):
    symbols: List[str]
    password: str
    volume: Optional[float] = None # 支持指定平仓手数
    direction: Optional[str] = None # 支持指定平仓方向 (用于区分多空对锁)
    order_id: Optional[str] = None # 支持基于订单ID平仓


class PositionsReconcileClearRequest(BaseModel):
    password: str


@router.get("", response_model=ApiResponse)
def get_positions(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    desired_mode = "sim"
    try:
        fa = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
        if fa and getattr(fa, "mode", None):
            desired_mode = fa.mode.value if hasattr(fa.mode, "value") else str(fa.mode)
    except Exception:
        desired_mode = "sim"

    executor_connected = False
    executor_is_real = False
    if EXECUTOR_AVAILABLE:
        try:
            executor = get_future_executor()
            if executor and getattr(executor, "connected", False):
                executor_connected = True
                executor_is_real = not getattr(executor, "is_sim", True)
        except Exception:
            executor_connected = False
            executor_is_real = False

    if desired_mode == "real" and ((not executor_connected) or (not executor_is_real)):
        return ApiResponse(
            code=0,
            msg="success",
            data=[],
        )

    # 从数据库获取持仓
    db_positions = db.query(Position).filter(Position.user_id == user.id, Position.volume > 0).order_by(Position.updated_at.desc()).all()
    
    # 尝试从TQSDK获取持仓
    tq_positions = {}
    if EXECUTOR_AVAILABLE:
        try:
            executor = get_future_executor()
            if executor:
                # 检查执行器是否连接，如果没有连接，尝试连接
                if not executor.connected:
                    logger.info("执行器未连接，尝试连接...")
                    logger.info("执行器未连接：本接口不阻塞等待连接（避免卡死/超时），将仅返回数据库持仓")
                
                # 获取持仓
                if executor.connected:
                    tq_positions = executor.get_positions()
        except Exception as e:
            logger.warning(f"从TQSDK获取持仓失败: {e}")
    
    # 合并同品种持仓逻辑
    merged_map = {}
    from app.services.trading_rules import TradingRules
    from app.core.cache_utils import get_cache
    from datetime import datetime
    now = datetime.now()
    
    # 处理数据库持仓
    rows = db_positions

    for r in rows:
        r_symbol = r.symbol or ""
        # 提取品种代码 (处理 SHFE.rb2605 -> rb2605)，统一转为小写以保持一致性
        symbol = (r_symbol.split('.')[-1] if '.' in r_symbol else r_symbol).lower()
        # 对于CZCE品种，将3位年份格式(如 ur609)转换为4位年份格式(如 ur2609)
        import re
        match = re.match(r'^([a-zA-Z]+)(\d{3})$', symbol)
        if match:
            prefix = match.group(1)
            year_digits = match.group(2)
            exchange = TradingRules.get_exchange_prefix(symbol)
            if exchange == 'CZCE':
                month = int(year_digits[-2:])
                if 1 <= month <= 12:
                    year = '2' + year_digits[0]
                    symbol = f"{prefix}{year}{year_digits[-2:]}"
        # 统一方向字符串
        direction = r.direction.value if hasattr(r.direction, 'value') else str(r.direction)
        if direction not in ['long', 'short']:
            direction = 'long'
        
        # 唯一键：品种 + 方向 + 模式
        key = f"{symbol}_{direction}_{r.mode}"
        
        # 获取实时行情和乘数
        multiplier = TradingRules.get_multiplier(symbol)
        price_data = get_cache("price", symbol=r_symbol) or get_cache("price", symbol=symbol)
        current_price = price_data.get("price") if price_data and isinstance(price_data, dict) else (r.current_price or 0.0)
        
        # 判断是否为今日开仓
        is_today_open = r.created_at and r.created_at.date() == now.date()

        # 使用实际成交价格（如果存在），否则使用下单价格
        actual_entry_price = getattr(r, 'actual_entry_price', r.entry_price) if getattr(r, 'actual_entry_price', r.entry_price) is not None else r.entry_price
        
        # 计算开仓手续费 (基于名义价值)
        open_fee = TradingRules.calculate_fee(symbol, r.volume, actual_entry_price or 0.0, is_open=True)
        
        # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
        raw_pnl = 0.0
        if actual_entry_price and current_price:
            if direction == "long":
                raw_pnl = (current_price - actual_entry_price) * r.volume * multiplier
            else:
                raw_pnl = (actual_entry_price - current_price) * r.volume * multiplier
        
        net_unrealized_pnl = raw_pnl - open_fee

        if key not in merged_map:
            merged_map[key] = {
                "id": r.id, # 使用其中一个ID
                "symbol": symbol,
                "direction": direction,
                "volume": r.volume,
                "target_volume": getattr(r, 'target_volume', r.volume),
                "filled_percentage": getattr(r, 'filled_percentage', 100.0),
                "entry_price_sum": (actual_entry_price or 0.0) * r.volume,
                "current_price": current_price,
                "unrealized_pnl": net_unrealized_pnl,
                "fee": open_fee,
                "market": r.market,
                "mode": r.mode,
                "created_at": r.updated_at,
                "ids": [r.id], # 记录所有被合并的ID
                "margin_sum": TradingRules.calculate_margin(symbol, r.volume, actual_entry_price or 0.0)
            }
        else:
            item = merged_map[key]
            item["volume"] += r.volume
            item["target_volume"] = (item.get("target_volume", 0) or 0) + (getattr(r, 'target_volume', r.volume) or 0)
            item["entry_price_sum"] += (actual_entry_price or 0.0) * r.volume
            item["unrealized_pnl"] += net_unrealized_pnl
            item["fee"] += open_fee
            item["ids"].append(r.id)
            item["margin_sum"] += TradingRules.calculate_margin(symbol, r.volume, actual_entry_price or 0.0)
            # 时间取最早的
            if r.updated_at and (not item["created_at"] or r.updated_at < item["created_at"]):
                item["created_at"] = r.updated_at

    # 处理TQSDK持仓
    for symbol, pos in tq_positions.items():
        # 提取品种代码 (处理 SHFE.rb2605 -> rb2605)，统一转为小写以保持一致性
        tq_symbol = (symbol.split('.')[-1] if '.' in symbol else symbol).lower()
        # 对于CZCE品种，将3位年份格式(如 ur609)转换为4位年份格式(如 ur2609)
        import re
        match = re.match(r'^([a-zA-Z]+)(\d{3})$', tq_symbol)
        if match:
            prefix = match.group(1)
            year_digits = match.group(2)
            exchange = TradingRules.get_exchange_prefix(tq_symbol)
            if exchange == 'CZCE':
                month = int(year_digits[-2:])
                if 1 <= month <= 12:
                    year = '2' + year_digits[0]
                    tq_symbol = f"{prefix}{year}{year_digits[-2:]}"
        # 统一方向字符串
        # 处理TQSDK的Entity对象
        if hasattr(pos, 'direction'):
            direction = "long" if pos.direction == "BUY" else "short"
        else:
            # 尝试获取多头和空头持仓
            pos_long = getattr(pos, 'pos_long', 0)
            pos_short = getattr(pos, 'pos_short', 0)
            if pos_long > 0:
                direction = "long"
            elif pos_short > 0:
                direction = "short"
            else:
                continue
        mode = "sim" if executor.is_sim else "real"
        
        # 唯一键：品种 + 方向 + 模式
        key = f"{tq_symbol}_{direction}_{mode}"
        
        # 获取实时行情和乘数
        multiplier = TradingRules.get_multiplier(tq_symbol)
        price_data = get_cache("price", symbol=symbol) or get_cache("price", symbol=tq_symbol)
        # 获取当前价格
        if hasattr(pos, 'last_price'):
            current_price = pos.last_price
        else:
            current_price = price_data.get("price") if price_data and isinstance(price_data, dict) else 0.0
        
        # 使用实际成交价格
        if hasattr(pos, 'position_price'):
            actual_entry_price = pos.position_price
        elif direction == "long" and hasattr(pos, 'open_price_long'):
            actual_entry_price = pos.open_price_long
        elif direction == "short" and hasattr(pos, 'open_price_short'):
            actual_entry_price = pos.open_price_short
        else:
            actual_entry_price = 0.0
        
        # 获取持仓量
        if hasattr(pos, 'volume'):
            volume = pos.volume
        elif direction == "long" and hasattr(pos, 'pos_long'):
            volume = pos.pos_long
        elif direction == "short" and hasattr(pos, 'pos_short'):
            volume = pos.pos_short
        else:
            volume = 0.0
        
        # 计算开仓手续费 (基于名义价值)
        open_fee = TradingRules.calculate_fee(tq_symbol, volume, actual_entry_price, is_open=True)
        
        # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
        raw_pnl = 0.0
        if actual_entry_price and current_price:
            if direction == "long":
                raw_pnl = (current_price - actual_entry_price) * volume * multiplier
            else:
                raw_pnl = (actual_entry_price - current_price) * volume * multiplier
        
        net_unrealized_pnl = raw_pnl - open_fee

        if key not in merged_map:
            merged_map[key] = {
                "id": 0, # TQSDK持仓没有ID
                "symbol": tq_symbol,
                "direction": direction,
                "volume": volume,
                "target_volume": volume,
                "filled_percentage": 100.0,
                "entry_price_sum": actual_entry_price * volume,
                "current_price": current_price,
                "unrealized_pnl": net_unrealized_pnl,
                "fee": open_fee,
                "market": "future",
                "mode": mode,
                "created_at": datetime.now(),
                "ids": [], # TQSDK持仓没有ID
                "margin_sum": TradingRules.calculate_margin(tq_symbol, volume, actual_entry_price)
            }
        else:
            continue

    data = []
    for key, item in merged_map.items():
        # 计算加权平均成交价
        avg_entry_price = item["entry_price_sum"] / item["volume"] if item["volume"] > 0 else 0.0
        
        # 计算杠杆后的收益率 (盈亏 / 总保证金)
        pnl_percent = 0.0
        if item["margin_sum"] > 0:
            pnl_percent = (item["unrealized_pnl"] / item["margin_sum"]) * 100
        
        # 计算持仓时间字符串
        hold_time_str = "未知"
        if item["created_at"]:
            delta = now - item["created_at"]
            days, hours, minutes = delta.days, delta.seconds // 3600, (delta.seconds % 3600) // 60
            hold_time_str = f"{days}天{hours}小时" if days > 0 else (f"{hours}小时{minutes}分" if hours > 0 else f"{minutes}分钟")

        # 策略信息
        ma_info = cache.get(f"strategy:ma_diff:{item['symbol']}")
        
        # 交割月信息
        delivery_info = None
        from app.services.trading_rules import TradingRules
        if not TradingRules.is_security(item["symbol"]):
            try:
                from engine.delivery_month_manager import DeliveryMonthManager
                dm_manager = DeliveryMonthManager()
                delivery_info = dm_manager.check_delivery_month(item["symbol"], item["volume"])
            except Exception as e:
                    logger.warning(f"获取交割月信息失败: {e}")
            
        # 计算目标仓位和成交比例
        target_volume = item.get("target_volume")
        filled_percentage = item.get("filled_percentage", 100.0)
        
        data.append({
            "id": item["id"],
            "symbol": item["symbol"],
            "direction": item["direction"],
            "volume": item["volume"],
            "target_volume": target_volume,
            "filled_percentage": filled_percentage,
            "entry_price": avg_entry_price,
            "current_price": item["current_price"],
            "unrealized_pnl": item["unrealized_pnl"],
            "pnl_percent": pnl_percent,
            "fee": item["fee"],
            "market": item["market"],
            "mode": item["mode"],
            "created_at": item["created_at"].isoformat() if item["created_at"] else None,
            "hold_time": hold_time_str,
            "ma_info": ma_info,
            "merged_ids": item["ids"],
            "delivery_info": delivery_info
        })
    
    return ApiResponse(code=0, msg="success", data=data)


@router.post("/reconcile/clear", response_model=ApiResponse)
def reconcile_clear_positions(
    body: PositionsReconcileClearRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(body.password, user.password_hash):
        return ApiResponse(code=1003, msg="密码错误", data=None)

    desired_mode = "sim"
    try:
        fa = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
        if fa and getattr(fa, "mode", None):
            desired_mode = fa.mode.value if hasattr(fa.mode, "value") else str(fa.mode)
    except Exception:
        desired_mode = "sim"

    executor_connected = False
    executor_is_real = False
    if EXECUTOR_AVAILABLE:
        try:
            executor = get_future_executor()
            if executor and getattr(executor, "connected", False):
                executor_connected = True
                executor_is_real = not getattr(executor, "is_sim", True)
        except Exception:
            executor_connected = False
            executor_is_real = False

    if desired_mode == "real" and executor_connected and executor_is_real:
        return ApiResponse(code=1010, msg="实盘已连接，禁止清理本地持仓", data=None)

    from datetime import datetime
    from app.core.cache_utils import invalidate_cache_for_user, delete_cache

    now = datetime.now()
    q = db.query(Position).filter(Position.user_id == user.id, Position.volume > 0)
    rows = q.all()
    affected = 0
    for r in rows:
        r.volume = 0.0
        if hasattr(r, "target_volume"):
            r.target_volume = 0.0
        if hasattr(r, "filled_percentage"):
            r.filled_percentage = 100.0
        if hasattr(r, "updated_at"):
            r.updated_at = now
        affected += 1
    db.commit()

    try:
        invalidate_cache_for_user(user.id)
        delete_cache("has_positions")
        cache.delete(f"dashboard:data:{user.id}")
    except Exception:
        pass

    log_operation(db, user.id, "reconcile_clear_positions", {"affected": affected}, get_client_ip(request))
    return ApiResponse(code=0, msg="success", data={"affected": affected})


@router.post("/close", response_model=ApiResponse)
def close_positions(
    body: PositionsCloseRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.info(f"Close request: user={user.username}, symbols={body.symbols}, volume={body.volume}, direction={body.direction}")
    
    if not verify_password(body.password, user.password_hash):
        logger.warning(f"Close rejected: invalid password, user={user.username}")
        return ApiResponse(code=1003, msg="密码错误", data=None)
    
    if not EXECUTOR_AVAILABLE:
        logger.warning("Close rejected: executor not available")
        return ApiResponse(code=1005, msg="执行器不可用", data=None)
    
    if settings.enable_trading_day_check:
        from app.services.trading_rules import TradingRules
        symbol_to_check = body.symbols[0] if body.symbols else "au"
        if not TradingRules.is_trading_time(symbol_to_check):
            logger.warning("Close rejected: not in trading time")
            return ApiResponse(code=1010, msg="当前不在交易时间内，禁止平仓", data=None)
    
    # 连接执行器
    # 在循环外创建执行器实例，避免频繁的连接和资源浪费
    try:
        # 获取期货执行器实例
        future_executor = get_future_executor()
        logger.info(f"Executor acquired: {future_executor}")
        
        # 检查执行器是否连接，如果没有连接，尝试连接
        if not future_executor.connected:
            logger.info("Executor not connected, connecting...")
            # 首先从数据库获取用户的期货账户配置
            from app.models.account import FutureAccount, FutureMode
            from app.core.encrypt import decrypt_account_password
            future_account = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
            
            if future_account and future_account.mode == FutureMode.real:
                # 连接实盘账户
                logger.info(f"连接实盘账户: {future_account.account_id}")
                # 解密密码
                password = decrypt_account_password(future_account.password_encrypted)
                connected = future_executor.connect(
                    account_id=future_account.account_id,
                    password=password,
                    is_sim=False,
                    future_company=future_account.future_company
                )
            else:
                # 连接模拟账户
                logger.info("连接模拟账户")
                if not settings.future_sim_account_id or not settings.future_sim_password:
                    results = []
                    for symbol in body.symbols:
                        results.append({"symbol": symbol, "success": False, "message": "missing sim account credentials"})
                    log_operation(db, user.id, "close_positions", {"symbols": body.symbols, "results": results}, get_client_ip(request))
                    return ApiResponse(code=1006, msg="未配置模拟账号，无法连接执行器", data={"results": results})
                connected = future_executor.connect(
                    account_id=settings.future_sim_account_id,
                    password=settings.future_sim_password,
                    is_sim=True
                )
            if not connected:
                logger.error("Executor connect failed")
                results = []
                for symbol in body.symbols:
                    results.append({"symbol": symbol, "success": False, "message": "executor connect failed"})
                log_operation(db, user.id, "close_positions", {"symbols": body.symbols, "results": results}, get_client_ip(request))
                return ApiResponse(code=0, msg="success", data={"results": results})
            logger.info("Executor connected")
    except Exception as e:
        logger.error(f"Get executor failed: {e}")
        import traceback
        logger.error(traceback.format_exc())
        results = []
        for symbol in body.symbols:
            results.append({"symbol": symbol, "success": False, "message": "get executor failed"})
        log_operation(db, user.id, "close_positions", {"symbols": body.symbols, "results": results}, get_client_ip(request))
        return ApiResponse(code=0, msg="success", data={"results": results})
    
    results = []
    from app.models.position import Position as PositionModel
    logger.info(f"User context: id={user.id}, username={user.username}")
    for symbol in body.symbols:
        # 查找该品种的所有持仓 (可能有多笔，需要按 body.volume 部分平仓或全部平仓)
        logger.info(f"执行平仓操作: symbol={symbol}, user_id={user.id}")
        try:
            
            # 格式化品种代码为TQSDK格式
            from engine.runner import format_tqsdk_symbol
            tqsdk_symbol = format_tqsdk_symbol(symbol)
            
            # 获取当前持仓
            try:
                # 先从 TQSDK 获取持仓
                positions = future_executor.get_positions()
                if positions is None:
                    logger.error("获取持仓失败: positions 为 None")
                    db.commit()
                    results.append({"symbol": symbol, "success": False, "message": "获取持仓失败"})
                    continue
                if not isinstance(positions, dict):
                    logger.error("获取持仓失败: positions 类型错误")
                    db.commit()
                    results.append({"symbol": symbol, "success": False, "message": "获取持仓失败"})
                    continue
                # 添加日志来调试持仓信息
                logger.info(f"获取到的持仓: {positions}")
                logger.info(f"tqsdk_symbol: {tqsdk_symbol}")
                logger.info(f"body.direction: {body.direction}")
                
                # 检查是否有持仓
                has_position = False
                position = None
                volume = 0
                effective_direction = body.direction
                
                if tqsdk_symbol in positions:
                    position = positions[tqsdk_symbol]
                    pos_long = int(getattr(position, "pos_long", 0) or 0)
                    pos_short = int(getattr(position, "pos_short", 0) or 0)
                    if effective_direction == "long" and pos_long > 0:
                        has_position = True
                        volume = pos_long
                    elif effective_direction == "short" and pos_short > 0:
                        has_position = True
                        volume = pos_short
                    elif effective_direction is None:
                        if pos_long > 0:
                            effective_direction = "long"
                            has_position = True
                            volume = pos_long
                        elif pos_short > 0:
                            effective_direction = "short"
                            has_position = True
                            volume = pos_short
                
                logger.info(f"has_position: {has_position}, volume: {volume}")
            except Exception as e:
                logger.error(f"获取持仓失败: {e}")
                db.commit()
                results.append({"symbol": symbol, "success": False, "message": f"获取持仓失败: {e}"})
                continue
            
            # 同时从数据库中获取持仓记录
            from app.models.position import Position, PositionMarket
            # 根据用户指定的方向查询对应的持仓记录
            query = db.query(Position).filter(
                Position.user_id == user.id,
                Position.market == PositionMarket.future,
                ((Position.symbol == symbol) | (Position.symbol == tqsdk_symbol)),
            )
            if effective_direction is not None:
                query = query.filter(Position.direction == effective_direction)
            db_positions = query.all()
            has_db_position = len(db_positions) > 0
            
            logger.info(f"数据库中的持仓记录: {len(db_positions)} 条")
            for db_pos in db_positions:
                logger.info(f"数据库持仓记录: id={db_pos.id}, symbol={db_pos.symbol}, direction={db_pos.direction}, user_id={db_pos.user_id}")
            
            if has_position:
                try:
                    from app.models.strategy import Strategy, StrategyStatus
                    strategy = db.query(Strategy).filter(Strategy.user_id == user.id).first()
                    if strategy:
                        strategy.status = StrategyStatus.paused
                        db.commit()
                        logger.info(f"策略已暂停，用户: {user.id}")
                except Exception as e:
                    logger.error(f"暂停策略失败: {e}")

                from app.core.cache_utils import get_cache_key
                cache.delete(get_cache_key("positions", user_id=user.id))
                cache.delete(get_cache_key("position_symbols"))
                cache.delete(get_cache_key("has_positions"))
                cache.delete("position:symbols")
                cache.delete("service:has_positions")

                # 执行实际的平仓交易
                direction = "SELL" if effective_direction == "long" else "BUY"
                
                # 获取当前价格作为限价，并考虑滑点
                try:
                    current_price = position.last_price
                    if future_executor.api:
                        try:
                            klines = future_executor.api.get_kline_serial(tqsdk_symbol, duration_seconds=60, data_length=1)
                            if klines is not None and len(klines) > 0:
                                current_price = klines['close'][-1]
                        except Exception as e:
                            logger.warning(f"获取K线数据失败，使用持仓价格: {e}")
                    
                    # 考虑滑点，调整平仓价格
                    from app.services.trading_rules import TradingRules
                    try:
                        slippage = TradingRules.get_slippage(symbol, current_price)
                    except Exception as e:
                        # 如果获取滑点失败，使用默认值作为fallback
                        logger.warning(f"获取滑点失败，使用默认值: {e}")
                        slippage = 1.0  # 默认滑点1个tick
                    # 平多头用卖价（减滑点），平空头用买价（加滑点）
                    adjusted_price = current_price - slippage if direction == "SELL" else current_price + slippage
                    logger.info(f"原始价格: {current_price}, 滑点: {slippage}, 调整后价格: {adjusted_price}")
                except Exception as e:
                    logger.error(f"获取当前价格失败: {e}")
                    db.commit()
                    results.append({"symbol": symbol, "success": False, "message": f"获取当前价格失败: {e}"})
                    continue
                
                # 确定平仓手数：使用用户指定的手数，如果没有指定则平全部
                close_volume = body.volume if body.volume is not None else volume
                # 确保平仓手数不超过持仓手数
                close_volume = min(close_volume, volume)
                
                # 执行平仓订单
                logger.info(f"[平仓开始] symbol={symbol}, direction={direction}, volume={close_volume}, price={adjusted_price}, order_id={body.order_id}, user_id={user.id}")
                try:
                    if body.order_id:
                        # 基于订单ID平仓
                        logger.info(f"[平仓方式] 基于订单ID: {body.order_id}")
                        order = future_executor.close_order(
                            order_id=body.order_id,
                            volume=close_volume,
                            price=adjusted_price,
                            timeout=30
                        )
                    else:
                        # 常规平仓
                        logger.info(f"[平仓方式] 常规平仓")
                        order = future_executor.place_order(
                            symbol=tqsdk_symbol,
                            direction=direction,
                            offset="CLOSE",
                            volume=close_volume,
                            price=adjusted_price
                        )
                    
                    if order:
                        logger.info(f"[平仓成功] order_id={order.order_id}, symbol={symbol}, volume={close_volume}, price={adjusted_price}")
                        
                        # 同步到数据库
                        future_executor.sync_to_db(db)
                        logger.info(f"[数据同步] 数据库同步完成，symbol={symbol}")
                        
                        # 清除所有与持仓相关的缓存
                        from app.core.cache_utils import get_cache_key
                        cache.delete(get_cache_key("positions", user_id=user.id))
                        cache.delete(get_cache_key("position_symbols"))
                        cache.delete(get_cache_key("has_positions"))
                        cache.delete("position:symbols")
                        cache.delete("service:has_positions")
                        cache.delete("service:status:tqsdk")
                        
                        # 添加成功结果
                        results.append({
                            "symbol": symbol,
                            "success": True,
                            "message": "平仓成功"
                        })
                        # 记录操作日志
                        log_operation(db, user.id, "close_positions", {"symbols": body.symbols, "results": [{"symbol": symbol, "success": True, "message": "平仓成功"}]}, get_client_ip(request))
                    else:
                        logger.error(f"[平仓失败] 未返回订单对象，symbol={symbol}, user_id={user.id}")
                        results.append({"symbol": symbol, "success": False, "message": "平仓订单下单失败"})
                except Exception as e:
                    logger.error(f"[平仓异常] symbol={symbol}, error={e}, user_id={user.id}")
                    import traceback
                    logger.error(f"[异常详情] {traceback.format_exc()}")
                    results.append({"symbol": symbol, "success": False, "message": f"执行平仓订单失败: {str(e)}"})
            elif has_db_position:
                try:
                    from app.models.strategy import Strategy, StrategyStatus
                    strategy = db.query(Strategy).filter(Strategy.user_id == user.id).first()
                    if strategy:
                        strategy.status = StrategyStatus.paused
                        db.commit()
                        logger.info(f"策略已暂停，用户: {user.id}")
                except Exception as e:
                    logger.error(f"暂停策略失败: {e}")

                # 如果数据库中有持仓记录，但是 TQSDK 中没有，直接删除数据库中的对应持仓记录
                logger.info(f"数据库中有持仓记录，但是 TQSDK 中没有，直接删除数据库中的对应持仓记录")
                for db_pos in db_positions:
                    logger.info(f"删除数据库持仓记录: id={db_pos.id}, symbol={db_pos.symbol}, user_id={db_pos.user_id}")
                    db.delete(db_pos)
                db.commit()
                logger.info(f"成功删除 {len(db_positions)} 条数据库持仓记录")
                
                # 再次检查数据库中的持仓记录，确保它们已经被删除
                after_q = db.query(Position).filter(
                    Position.user_id == user.id,
                    Position.market == PositionMarket.future,
                    ((Position.symbol == symbol) | (Position.symbol == tqsdk_symbol)),
                )
                if effective_direction is not None:
                    after_q = after_q.filter(Position.direction == effective_direction)
                db_positions_after = after_q.all()
                if db_positions_after:
                    logger.warning(f"平仓后数据库中仍有 {len(db_positions_after)} 条对应持仓记录")
                    for pos in db_positions_after:
                        logger.warning(f"持仓记录: id={pos.id}, symbol={pos.symbol}, user_id={pos.user_id}, updated_at={pos.updated_at}")
                else:
                    logger.info("平仓后数据库中没有对应持仓记录")
                
                from app.core.cache_utils import get_cache_key
                cache.delete(get_cache_key("positions", user_id=user.id))
                cache.delete(get_cache_key("position_symbols"))
                cache.delete(get_cache_key("has_positions"))
                cache.delete("position:symbols")
                cache.delete("service:has_positions")
                cache.delete("service:status:tqsdk")
                cache.delete("service:heartbeat:price")
                
                # 添加成功结果
                results.append({
                    "symbol": symbol,
                    "success": True,
                    "message": "平仓成功"
                })
            else:
                logger.info(f"没有找到持仓记录: symbol={symbol}, user_id={user.id}")
                results.append({"symbol": symbol, "success": False, "message": "持仓不存在"})
        except Exception as e:
            logger.error(f"获取持仓失败: {e}")
            db.commit()
            results.append({"symbol": symbol, "success": False, "message": f"获取持仓失败: {e}"})
            continue

    # 清除缓存
    from app.core.cache_utils import get_cache_key
    cache.delete(get_cache_key("positions", user_id=user.id))
    cache.delete(get_cache_key("position_symbols"))
    cache.delete(get_cache_key("has_positions"))
    cache.delete("position:symbols")
    cache.delete("service:has_positions")
    cache.delete("service:status:tqsdk")
    cache.delete("service:heartbeat:price")
    
    # 清理缓存
    cache.clear_pattern(f"data:{user.id}:account*")
    cache.clear_pattern(f"data:{user.id}:dashboard*")
    cache.clear_pattern(f"account:{user.id}:*")
    cache.clear_pattern(f"dashboard:{user.id}:*")
    
    log_operation(db, user.id, "close_positions", {"symbols": body.symbols, "results": results}, get_client_ip(request))
    return ApiResponse(code=0, msg="success", data={"results": results})


@router.get("/close/preview", response_model=ApiResponse)
async def get_close_preview(symbol: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """获取平仓预览数据：预计盈亏、手续费及滑点影响"""
    from app.models.position import Position
    from app.services.trading_rules import TradingRules
    
    # 查找该品种的所有持仓并聚合
    query = db.query(Position).filter(Position.user_id == user.id)
    if '.' in symbol:
        query = query.filter(Position.symbol == symbol)
    else:
        query = query.filter(Position.symbol.like(f"%.{symbol}"))
        
    positions = query.all()
    if not positions:
        return ApiResponse(code=1004, msg="未找到该持仓", data=None)
    
    total_volume = sum(p.volume for p in positions)
    # 计算加权平均开仓价
    total_entry_notional = sum((p.entry_price or 0.0) * p.volume for p in positions)
    avg_entry_price = total_entry_notional / total_volume if total_volume > 0 else 0.0
    # 已产生的开仓总手续费
    total_opening_fee = sum(p.fee or 0.0 for p in positions)
    
    # 使用第一笔持仓的属性作为参考（假设同一品种方向和市场一致）
    ref_pos = positions[0]
    direction = ref_pos.direction
    market = ref_pos.market
    current_price = ref_pos.current_price or 0.0
    
    # 1. 计算预计成交价格 (考虑滑点)
    from app.services.trading_rules import TradingRules
    slippage = TradingRules.get_slippage(symbol, current_price)
    
    # 平多头用卖价（减滑点），平空头用买价（加滑点）
    estimated_exit_price = current_price - slippage if direction == "long" else current_price + slippage
    
    # 2. 计算预计手续费 (平仓费)
    estimated_exit_fee = TradingRules.calculate_fee(symbol, total_volume, estimated_exit_price)
    
    # 3. 计算预计盈亏
    multiplier = TradingRules.get_multiplier(symbol)
    if direction == "long":
        pnl = (estimated_exit_price - avg_entry_price) * total_volume * multiplier
    else:
        pnl = (avg_entry_price - estimated_exit_price) * total_volume * multiplier
    
    # 实际净盈亏 = 差价盈亏 - 开仓手续费 - 预计平仓手续费
    actual_pnl = pnl - total_opening_fee - estimated_exit_fee
    
    return ApiResponse(
        code=0,
        msg="success",
        data={
            "symbol": symbol,
            "volume": total_volume,
            "entry_price": avg_entry_price,
            "current_price": current_price,
            "estimated_exit_price": estimated_exit_price,
            "slippage": slippage,
            "opening_fee": total_opening_fee,
            "estimated_exit_fee": estimated_exit_fee,
            "estimated_pnl": pnl,
            "net_pnl": actual_pnl,
            "margin_released": TradingRules.calculate_margin(symbol, total_volume, avg_entry_price)
        }
    )
