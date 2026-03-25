from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List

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


@router.get("", response_model=ApiResponse)
def get_positions(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # 直接从数据库获取持仓，只查询需要的字段
    rows = db.query(
        Position.id, 
        Position.user_id, 
        Position.symbol, 
        Position.direction, 
        Position.volume, 
        Position.entry_price, 
        Position.current_price, 
        Position.unrealized_pnl, 
        Position.market, 
        Position.mode,
        Position.created_at
    ).filter(Position.user_id == user.id).order_by(Position.updated_at.desc()).all()
    
    data = []
    for r in rows:
        # 安全处理字段
        r_symbol = r.symbol or ""
        r_direction = r.direction or ""
        r_market = r.market or ""
        r_mode = r.mode or "sim"
        r_created_at = r.created_at
        
        # 提取品种代码 (处理 SHFE.rb2605 -> rb2605)
        symbol = r_symbol.split('.')[1] if '.' in r_symbol else r_symbol
        
        from app.services.trading_rules import TradingRules
        from datetime import datetime
        now = datetime.now()
        
        # 计算开仓手续费 (基于名义价值)
        open_fee = TradingRules.calculate_fee(symbol, r.volume, r.entry_price or 0.0)
        
        # 尝试从缓存获取最新价格
        current_price = r.current_price or 0.0
        
        # 计算平仓手续费预估 (基于当前价格)
        close_fee = TradingRules.calculate_fee(symbol, r.volume, current_price or (r.entry_price or 0.0), is_open=False)
        
        # 判断是否为今日开仓
        is_today_open = r_created_at and r_created_at.date() == now.date()
        
        # 只有今日开仓的部分，盈亏和资产才需要扣除开平双边手续费
        total_fees = open_fee + close_fee if is_today_open else close_fee
        
        unrealized_pnl = (r.unrealized_pnl or 0.0) - total_fees
        
        try:
            price_data = cache.get(f"price:{symbol}")
            if price_data and isinstance(price_data, dict):
                latest_price = price_data.get("price") or price_data.get("last_price")
                if latest_price:
                    current_price = latest_price
                    # 重新计算平仓费预估
                    close_fee = TradingRules.calculate_fee(symbol, r.volume, latest_price, is_open=False)
                    total_fees = open_fee + close_fee if is_today_open else close_fee
                    
                    # 动态计算浮动盈亏 (不存库)
                    if r.entry_price:
                        multiplier = TradingRules.get_multiplier(symbol)
                        direction_val = r.direction or "long"
                        if direction_val == "long" or direction_val == 1:
                            unrealized_pnl = (latest_price - r.entry_price) * r.volume * multiplier
                        else:
                            unrealized_pnl = (r.entry_price - latest_price) * r.volume * multiplier
                        
                        unrealized_pnl -= total_fees
        except Exception:
            pass

        # 计算持仓时间
        hold_time_str = "未知"
        if r_created_at:
            delta = datetime.now() - r_created_at
            days = delta.days
            hours, remainder = divmod(delta.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            
            if days > 0:
                hold_time_str = f"{days}天{hours}小时"
            elif hours > 0:
                hold_time_str = f"{hours}小时{minutes}分"
            else:
                hold_time_str = f"{minutes}分钟"

        # 尝试从缓存获取 MA Diff 信息
        ma_info = None
        try:
            ma_info = cache.get(f"strategy:ma_diff:{symbol}")
        except Exception:
            pass
            
        data.append({
            "id": r.id,
            "symbol": symbol,
            "direction": r_direction,
            "volume": r.volume,
            "entry_price": r.entry_price,
            "current_price": current_price,
            "unrealized_pnl": unrealized_pnl,
            "fee": open_fee,
            "market": r_market,
            "mode": r_mode,
            "created_at": r_created_at.isoformat() if r_created_at else None,
            "hold_time": hold_time_str,
            "ma_info": ma_info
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
    for symbol in body.symbols:
        # 获取持仓的市场类型
        # 首先尝试直接匹配，只查询需要的字段
        position = db.query(Position.id, Position.user_id, Position.symbol, Position.direction, Position.volume, Position.entry_price, Position.current_price, Position.unrealized_pnl, Position.market, Position.mode).filter(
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
                
                position = db.query(Position.id, Position.user_id, Position.symbol, Position.direction, Position.volume, Position.entry_price, Position.current_price, Position.unrealized_pnl, Position.market, Position.mode).filter(
                    Position.user_id == user.id,
                    Position.symbol == stock_symbol
                ).first()
            
            # 对于期货代码，尝试添加交易所前缀
            if not position:
                # 本地实现format_tqsdk_symbol函数
                def format_tqsdk_symbol(symbol):
                    """格式化合约代码为TQSDK格式"""
                    # TQSDK合约格式: 交易所.合约代码
                    # 例如: SHFE.rb2605
                    # 这里简单处理，默认使用SHFE交易所
                    return f"SHFE.{symbol}"
                
                tqsdk_symbol = format_tqsdk_symbol(symbol)
                position = db.query(Position.id, Position.user_id, Position.symbol, Position.direction, Position.volume, Position.entry_price, Position.current_price, Position.unrealized_pnl, Position.market, Position.mode).filter(
                    Position.user_id == user.id,
                    Position.symbol == tqsdk_symbol
                ).first()
        
        # 检查持仓是否存在
        if not position:
            results.append({
                "symbol": symbol,
                "success": False,
                "order_id": None,
                "message": "持仓不存在"
            })
            continue
        
        market = position.market.value if position and position.market else "future"
        order = None
        
        # 检查交易时间
        is_trading_time = True # 开发模式：跳过交易时间检查以方便验证
        if False: # 原逻辑暂时禁用
            if market == "stock":
                # 股票交易时间：9:30-11:30, 13:00-15:00
                if ((hour == 9 and minute >= 30) or (hour == 10) or (hour == 11 and minute < 30)) or \
                   ((hour == 13 and minute >= 0) or (hour == 14) or (hour == 15 and minute < 0)):
                    is_trading_time = True
            else:
                # 提取品种代码
                symbol_code = position.symbol.split('.')[1] if '.' in position.symbol else position.symbol
                # 期货交易时间
                # 螺纹钢、热轧卷板、橡胶、燃料油、石油沥青：21:00-23:00
                if symbol_code.lower().startswith('rb') or symbol_code.lower().startswith('hc') or symbol_code.lower().startswith('ru') or symbol_code.lower().startswith('fu') or symbol_code.lower().startswith('bu'):
                    if (hour >= 21 and hour < 23):
                        is_trading_time = True
                    # 期货白天交易时间：9:00-11:30, 13:30-15:00
                    if ((hour == 9 and minute >= 0) or (hour == 10) or (hour == 11 and minute < 30)) or \
                       ((hour == 13 and minute >= 30) or (hour == 14) or (hour == 15 and minute < 0)):
                        is_trading_time = True
                else:
                    # 其他期货品种：21:00-23:30（农产品）或 21:00-1:00（金属）
                    if (hour >= 21) or (hour < 1):
                        is_trading_time = True
                    # 期货白天交易时间：9:00-11:30, 13:30-15:00
                    if ((hour == 9 and minute >= 0) or (hour == 10) or (hour == 11 and minute < 30)) or \
                       ((hour == 13 and minute >= 30) or (hour == 14) or (hour == 15 and minute < 0)):
                        is_trading_time = True
        
        if not is_trading_time:
            logger.warning(f"平仓失败: {symbol} 不在交易时间段 (hour={hour}, minute={minute})")
            results.append({
                "symbol": symbol,
                "success": False,
                "order_id": None,
                "message": "非交易时间，无法平仓"
            })
            continue
        
        # 平仓时使用数据库中存储的完整符号（可能带有交易所前缀）
        close_symbol = position.symbol if position else symbol
        
        if market == "stock" and get_stock_executor:
            stock_executor = get_stock_executor()
            if stock_executor.connected:
                order = stock_executor.close_position(close_symbol)
            else:
                logger.warning(f"平仓失败: 股票执行器未连接, symbol={close_symbol}")
        else:
            if get_future_executor:
                future_executor = get_future_executor()
                # 即使执行器没连接，我们也可以尝试从数据库直接删除模拟持仓（仿真模式）
                if future_executor.connected:
                    order = future_executor.close_position(close_symbol)
                elif position.mode == "sim":
                    # 对于仿真持仓，如果执行器未连接，直接从数据库移除并记录订单
                    logger.info(f"执行器未连接，正在执行仿真平仓: {close_symbol}")
                    try:
                        from app.models.position import Position as PositionModel
                        from app.models.order import Order as OrderModel, OrderStatus, OrderDirection, Market as MarketEnum
                        from app.models.account import Account as AccountModel
                        from app.services.trading_rules import TradingRules
                        
                        # 1. 计算平仓价格（考虑滑点）
                        current_price = position.current_price or 0.0
                        slippage = 0.0
                        if market == "stock":
                            slippage = current_price * 0.0001
                        else:
                            # 简单起见，期货滑点固定为 1 个最小变动单位 (如 rb 是 1.0)
                            slippage = 1.0 if close_symbol.startswith('rb') else 0.2
                            
                        # 平多头用卖价（减滑点），平空头用买价（加滑点）
                        exit_price = current_price - slippage if position.direction == "long" else current_price + slippage
                        
                        # 2. 计算手续费
                        exit_fee = TradingRules.calculate_fee(close_symbol, position.volume, exit_price)
                        
                        # 3. 计算实际盈亏 (PnL = (Exit - Entry) * Vol * Multiplier - Opening Fee - Exit Fee)
                        multiplier = TradingRules.get_multiplier(close_symbol)
                        if position.direction == "long":
                            pnl = (exit_price - position.entry_price) * position.volume * multiplier
                        else:
                            pnl = (position.entry_price - exit_price) * position.volume * multiplier
                        
                        # 总盈亏 = 差价盈亏 - 开仓手续费 - 平仓手续费
                        actual_pnl = pnl - (position.fee or 0.0) - exit_fee
                        
                        # 4. 记录成交订单
                        db_order = OrderModel(
                            user_id=user.id,
                            symbol=close_symbol,
                            direction=OrderDirection.sell if position.direction == "long" else OrderDirection.buy,
                            volume=position.volume,
                            price=exit_price,
                            status=OrderStatus.filled,
                            order_id=f"MANUAL_CLOSE_{int(time.time())}",
                            market=MarketEnum.stock if market == "stock" else MarketEnum.future,
                            pnl=actual_pnl,
                            fee=exit_fee + (position.fee or 0.0) # 记录总手续费
                        )
                        db.add(db_order)
                        
                        # 5. 更新账户资金
                        account = db.query(AccountModel).filter(AccountModel.user_id == user.id).first()
                        if account:
                            # 1. 更新已实现盈亏
                            account.realized_pnl = (account.realized_pnl or 0.0) + actual_pnl
                            # 2. 更新静态权益 (Static Balance += PnL)
                            account.static_balance = (account.static_balance or 100000.0) + actual_pnl
                            # 3. 更新动态权益 (此时没有浮动盈亏了，动态权益 = 静态权益)
                            account.total_asset = account.static_balance
                            # 4. 更新今日总盈亏
                            account.today_pnl = (account.today_pnl or 0.0) + actual_pnl
                            # 5. 更新可用资金 (释放保证金 + 盈亏)
                            account.available = account.total_asset
                            
                            # 6. 记录资金流水
                            from app.models.account import BalanceLog
                            db_log = BalanceLog(
                                user_id=user.id,
                                log_type="trade_pnl",
                                amount=actual_pnl,
                                balance_after=account.static_balance,
                                symbol=close_symbol,
                                order_id=db_order.order_id,
                                remark=f"手动平仓: {close_symbol}, 盈亏: {actual_pnl:.2f} (含费)"
                            )
                            db.add(db_log)
                        
                        # 7. 使用 ORM 删除持仓记录
                        db_pos_to_delete = db.query(PositionModel).filter(PositionModel.id == position.id).first()
                        if db_pos_to_delete:
                            db.delete(db_pos_to_delete)
                        db.commit()
                        
                        # 构造一个伪造的 order 对象以通过后续逻辑
                        class MockOrder:
                            def __init__(self, order_id, pnl):
                                self.order_id = order_id
                                self.pnl = pnl
                        order = MockOrder(db_order.order_id, actual_pnl)
                    except Exception as e:
                        db.rollback()
                        logger.error(f"仿真平仓失败: {e}")
                else:
                    logger.warning(f"平仓失败: 期货执行器未连接且非仿真模式, symbol={close_symbol}")
        
        results.append({
            "symbol": symbol,
            "success": order is not None,
            "order_id": order.order_id if order else None,
            "message": "平仓成功" if order else "平仓失败"
        })
        
        # 发送推送通知
        if order:
            try:
                from app.main import push_service
                from app.services.notification_formatter import NotificationFormatter
                if push_service:
                    from app.core.alert import notifier as alert_notifier
                    # 使用格式化器生成品牌化的通知
                    notification_data = NotificationFormatter.format_close_position(
                        symbol=symbol,
                        pnl=order.pnl if hasattr(order, 'pnl') else 0,
                        volume=position.volume if position else 0,
                        url="/positions"
                    )
                    push_service.send_formatted_notification(user, notification_data)
                    
                    # 同时发送到 Webhook
                    try:
                        alert_notifier.send_alert(
                            title=notification_data.get("title", "手动平仓提醒"),
                            message=notification_data.get("body", "")
                        )
                    except Exception:
                        pass
            except ImportError:
                pass
            except Exception as e:
                logger.error(f"发送平仓通知失败: {e}")
    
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
    
    position = db.query(Position).filter(Position.user_id == user.id, Position.symbol == symbol).first()
    if not position:
        return ApiResponse(code=1004, msg="未找到该持仓", data=None)
    
    # 1. 获取当前价格与滑点
    current_price = position.current_price or 0.0
    slippage = 0.0
    if position.market == "stock":
        slippage = current_price * 0.0001
    else:
        slippage = 1.0 if symbol.startswith('rb') else 0.2
        
    # 平多头用卖价（减滑点），平空头用买价（加滑点）
    estimated_exit_price = current_price - slippage if position.direction == "long" else current_price + slippage
    
    # 2. 计算预计手续费 (平仓费)
    estimated_exit_fee = TradingRules.calculate_fee(symbol, position.volume, estimated_exit_price)
    
    # 3. 计算预计盈亏
    multiplier = TradingRules.get_multiplier(symbol)
    if position.direction == "long":
        pnl = (estimated_exit_price - position.entry_price) * position.volume * multiplier
    else:
        pnl = (position.entry_price - estimated_exit_price) * position.volume * multiplier
    
    # 实际净盈亏 = 差价盈亏 - 开仓手续费 - 预计平仓手续费
    actual_pnl = pnl - (position.fee or 0.0) - estimated_exit_fee
    
    return ApiResponse(
        code=0,
        msg="success",
        data={
            "symbol": symbol,
            "volume": position.volume,
            "entry_price": position.entry_price,
            "current_price": current_price,
            "estimated_exit_price": estimated_exit_price,
            "slippage": slippage,
            "opening_fee": position.fee or 0.0,
            "estimated_exit_fee": estimated_exit_fee,
            "estimated_pnl": pnl,
            "net_pnl": actual_pnl,
            "margin_released": TradingRules.calculate_margin(symbol, position.volume, position.entry_price)
        }
    )
