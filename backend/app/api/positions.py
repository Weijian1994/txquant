from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional

from sqlalchemy import text
from app.db import get_db
from app.models.user import User
from app.models.position import Position
from app.schemas.common import ApiResponse
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.core.operation_log import get_client_ip, log_operation
from app.core.cache import cache
import logging
import time

logger = logging.getLogger(__name__)





# 延迟导入，避免启动时失败
EXECUTOR_AVAILABLE = True
get_future_executor = None
get_stock_executor = None

# 尝试导入执行器
try:
    from executor.future_executor import get_executor as get_future_executor
    from executor.stock_executor import get_stock_executor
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


@router.get("", response_model=ApiResponse)
def get_positions(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 直接从数据库获取持仓，确保包含所有需要的字段
    rows = db.query(Position).filter(Position.user_id == user.id).order_by(Position.updated_at.desc()).all()
    
    # 合并同品种持仓逻辑
    merged_map = {}
    from app.services.trading_rules import TradingRules
    from datetime import datetime
    now = datetime.now()

    for r in rows:
        r_symbol = r.symbol or ""
        # 提取品种代码 (处理 SHFE.rb2605 -> rb2605)
        symbol = r_symbol.split('.')[1] if '.' in r_symbol else r_symbol
        # 统一方向字符串
        direction = r.direction.value if hasattr(r.direction, 'value') else str(r.direction)
        if direction not in ['long', 'short']:
            direction = 'long'
        
        # 唯一键：品种 + 方向 + 模式
        key = f"{symbol}_{direction}_{r.mode}"
        
        # 获取实时行情和乘数
        multiplier = TradingRules.get_multiplier(symbol)
        price_data = cache.get(f"price:{r_symbol}") or cache.get(f"price:{symbol}")
        current_price = price_data.get("price") if price_data and isinstance(price_data, dict) else (r.current_price or 0.0)
        
        # 判断是否为今日开仓
        is_today_open = r.created_at and r.created_at.date() == now.date()

        # 使用实际成交价格（如果存在），否则使用下单价格
        actual_entry_price = r.actual_entry_price if r.actual_entry_price is not None else r.entry_price
        
        # 计算开平双边手续费 (基于名义价值)
        open_fee = TradingRules.calculate_fee(symbol, r.volume, actual_entry_price or 0.0, is_open=True)
        close_fee = TradingRules.calculate_fee(symbol, r.volume, current_price, is_open=False, is_today=is_today_open)
        
        total_fees_to_deduct = (open_fee + close_fee) if is_today_open else close_fee
        
        raw_pnl = 0.0
        if actual_entry_price and current_price:
            if direction == "long":
                raw_pnl = (current_price - actual_entry_price) * r.volume * multiplier
            else:
                raw_pnl = (actual_entry_price - current_price) * r.volume * multiplier
        
        net_unrealized_pnl = raw_pnl - total_fees_to_deduct

        if key not in merged_map:
            merged_map[key] = {
                "id": r.id, # 使用其中一个ID
                "symbol": symbol,
                "direction": direction,
                "volume": r.volume,
                "target_volume": r.target_volume,
                "filled_percentage": r.filled_percentage,
                "entry_price_sum": (actual_entry_price or 0.0) * r.volume,
                "current_price": current_price,
                "unrealized_pnl": net_unrealized_pnl,
                "fee": open_fee,
                "market": r.market,
                "mode": r.mode,
                "created_at": r.created_at,
                "ids": [r.id], # 记录所有被合并的ID
                "margin_sum": TradingRules.calculate_margin(symbol, r.volume, actual_entry_price or 0.0)
            }
        else:
            item = merged_map[key]
            item["volume"] += r.volume
            item["target_volume"] = (item.get("target_volume", 0) or 0) + (r.target_volume or 0)
            item["entry_price_sum"] += (actual_entry_price or 0.0) * r.volume
            item["unrealized_pnl"] += net_unrealized_pnl
            item["fee"] += open_fee
            item["ids"].append(r.id)
            item["margin_sum"] += TradingRules.calculate_margin(symbol, r.volume, actual_entry_price or 0.0)
            # 时间取最早的
            if r.created_at and (not item["created_at"] or r.created_at < item["created_at"]):
                item["created_at"] = r.created_at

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


@router.post("/close", response_model=ApiResponse)
def close_positions(
    body: PositionsCloseRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 打印调试信息
    logger.info(f"收到平仓请求: 用户={user.username}, 品种={body.symbols}")
    
    if not verify_password(body.password, user.password_hash):
        logger.warning(f"平仓失败: 密码错误, 用户={user.username}")
        return ApiResponse(code=1003, msg="密码错误", data=None)
    
    if not EXECUTOR_AVAILABLE:
        logger.warning("平仓失败: 执行器模块导入失败")
        return ApiResponse(code=1005, msg="执行器不可用", data=None)
    
    # 调试：打印当前时间
    import datetime
    now = datetime.datetime.now()
    logger.info(f"当前服务器时间: {now.strftime('%Y-%m-%d %H:%M:%S')}")
    
    hour = now.hour
    minute = now.minute
    weekday = now.weekday()  # 0-4 表示周一至周五
    
    # 检查是否是交易日
    if False: # 开发模式：跳过交易日检查
        if weekday >= 5:  # 周六或周日
            logger.warning(f"平仓失败: 非交易日 (weekday={weekday})")
            return ApiResponse(code=1006, msg="非交易日，无法平仓", data=None)
    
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
    from app.models.position import Position as PositionModel
    for symbol in body.symbols:
        # 查找该品种的所有持仓 (可能有多笔，需要按 body.volume 部分平仓或全部平仓)
        # 处理 symbol 格式 (支持带前缀或不带前缀)
        query = db.query(PositionModel).filter(PositionModel.user_id == user.id)
        if '.' in symbol:
            query = query.filter(PositionModel.symbol == symbol)
        else:
            # 模糊匹配 (处理 SHFE.rb2605 这种存储格式)
            query = query.filter(PositionModel.symbol.like(f"%.{symbol}"))
            
        # 如果指定了方向，则按方向过滤
        if body.direction:
            query = query.filter(PositionModel.direction == body.direction)
            
        positions_to_close = query.all()
        
        if not positions_to_close:
            results.append({"symbol": symbol, "success": False, "message": "持仓不存在"})
            continue

        # 确定要平仓的总手数
        total_volume_available = sum(p.volume for p in positions_to_close)
        volume_to_close = body.volume if body.volume is not None else total_volume_available
        
        if volume_to_close > total_volume_available:
            results.append({"symbol": symbol, "success": False, "message": f"平仓手数({volume_to_close})超过持仓总量({total_volume_available})"})
            continue
            
        if volume_to_close <= 0:
            results.append({"symbol": symbol, "success": False, "message": "平仓手数必须大于0"})
            continue

        # 执行平仓逻辑 (逐笔平仓，直到达到指定手数)
        remaining_to_close = volume_to_close
        symbol_success = True
        order = None # 用于兼容后续通知逻辑
        
        for pos in positions_to_close:
            if remaining_to_close <= 0: break
            
            close_vol = min(pos.volume, remaining_to_close)
            market = pos.market.value if pos.market else "future"
            close_symbol = pos.symbol
            
            # 记录该笔持仓是否成功平仓
            this_pos_success = False
            order = None

            if market == "stock" and get_stock_executor:
                stock_executor = get_stock_executor()
                if stock_executor.connected:
                    # 股票通常不支持部分平仓（最小单位100股），这里简化处理
                    order = stock_executor.close_position(close_symbol)
                    if order: this_pos_success = True
                else:
                    logger.warning(f"平仓失败: 股票执行器未连接, symbol={close_symbol}")
            else:
                if get_future_executor:
                    future_executor = get_future_executor()
                    if future_executor.connected:
                        # 期货执行器支持指定手数
                        order = future_executor.close_position(close_symbol, volume=close_vol)
                        if order: this_pos_success = True
                    elif pos.mode == "sim":
                        # 对于仿真持仓，如果执行器未连接，直接从数据库移除并记录订单
                        logger.info(f"执行器未连接，正在执行仿真平仓: {close_symbol}, 手数: {close_vol}")
                        try:
                            from app.models.order import Order as OrderModel, OrderStatus, OrderDirection, Market as MarketEnum
                            from app.models.account import Account as AccountModel
                            from app.services.trading_rules import TradingRules
                            
                            # 1. 计算平仓价格（考虑滑点）
                            current_price = pos.current_price or 0.0
                            # 判断是否为今日持仓
                            from datetime import datetime
                            is_today = pos.created_at and pos.created_at.date() == datetime.now().date()
                            
                            slippage = TradingRules.get_slippage(close_symbol, current_price)
                            
                            exit_price = current_price - slippage if pos.direction == "long" else current_price + slippage
                            
                            # 2. 计算手续费 (基于本次平仓的手数，考虑平今)
                            exit_fee = TradingRules.calculate_fee(close_symbol, close_vol, exit_price, is_open=False, is_today=is_today)
                            
                            # 3. 计算实际盈亏 (基于本次平仓的手数)
                            multiplier = TradingRules.get_multiplier(close_symbol)
                            if pos.direction == "long":
                                pnl = (exit_price - pos.entry_price) * close_vol * multiplier
                            else:
                                pnl = (pos.entry_price - exit_price) * close_vol * multiplier
                            
                            # 分摊开仓手续费
                            pro_rata_open_fee = (pos.fee or 0.0) * (close_vol / pos.volume)
                            actual_pnl = pnl - pro_rata_open_fee - exit_fee
                            
                            # 4. 记录成交订单
                            db_order = OrderModel(
                                user_id=user.id,
                                symbol=close_symbol,
                                direction=OrderDirection.sell if pos.direction == "long" else OrderDirection.buy,
                                volume=close_vol,
                                price=exit_price,
                                status=OrderStatus.filled,
                                order_id=f"MANUAL_CLOSE_{int(time.time())}_{pos.id}",
                                market=MarketEnum.stock if market == "stock" else MarketEnum.future,
                                pnl=actual_pnl,
                                fee=exit_fee + pro_rata_open_fee
                            )
                            db.add(db_order)
                            
                            # 5. 更新账户资金
                            account = db.query(AccountModel).filter(AccountModel.user_id == user.id).first()
                            if account:
                                account.realized_pnl = (account.realized_pnl or 0.0) + actual_pnl
                                account.static_balance = (account.static_balance or 100000.0) + actual_pnl
                                account.total_asset = (account.total_asset or 100000.0) + actual_pnl
                                account.today_pnl = (account.today_pnl or 0.0) + actual_pnl
                                account.available = (account.available or 100000.0) + actual_pnl
                                
                                from app.models.account import BalanceLog
                                db_log = BalanceLog(
                                    user_id=user.id,
                                    log_type="trade_pnl",
                                    amount=actual_pnl,
                                    balance_after=account.static_balance,
                                    symbol=close_symbol,
                                    order_id=db_order.order_id,
                                    remark=f"手动平仓: {close_symbol}, 手数: {close_vol}, 盈亏: {actual_pnl:.2f}"
                                )
                                db.add(db_log)
                            
                            # 6. 更新持仓记录
                            if close_vol >= pos.volume:
                                # 全部平仓，删除记录
                                db.delete(pos)
                            else:
                                # 部分平仓，减少手数和按比例减少手续费记录
                                pos.volume -= close_vol
                                pos.fee = (pos.fee or 0.0) - pro_rata_open_fee
                                # 强制更新 updated_at
                                from sqlalchemy import func
                                pos.updated_at = func.now()
                            
                            db.commit()
                            this_pos_success = True
                            
                            class MockOrder:
                                def __init__(self, order_id, pnl, volume):
                                    self.order_id = order_id
                                    self.pnl = pnl
                                    self.volume = volume
                            order = MockOrder(db_order.order_id, actual_pnl, close_vol)
                            
                        except Exception as e:
                            db.rollback()
                            logger.error(f"仿真平仓失败: {e}")
                    else:
                        logger.warning(f"平仓失败: 期货执行器未连接且非仿真模式, symbol={close_symbol}")

            if this_pos_success:
                remaining_to_close -= close_vol
                # 发送通知
                try:
                    from app.main import push_service
                    from app.services.notification_formatter import NotificationFormatter
                    if push_service:
                        notification_data = NotificationFormatter.format_close_position(
                            symbol=symbol,
                            pnl=order.pnl if hasattr(order, 'pnl') else 0,
                            volume=close_vol,
                            url="/positions"
                        )
                        push_service.send_formatted_notification(user, notification_data)
                except Exception as e:
                    logger.error(f"发送平仓通知失败: {e}")
            else:
                symbol_success = False

        results.append({
            "symbol": symbol,
            "success": symbol_success,
            "message": "平仓成功" if symbol_success else "部分或全部平仓失败"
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
        logger.error(f"同步数据失败: {e}")
    
    # 清除缓存
    cache.delete(f"positions:{user.id}")
    
    # 通知价格服务 V2 持仓变化
    try:
        from app.services.price_service_v2 import get_price_service_v2
        price_service_v2 = get_price_service_v2()
        import asyncio
        asyncio.create_task(price_service_v2.notify_position_change())
    except Exception as e:
        logger.debug(f"通知价格服务失败: {e}")
    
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
