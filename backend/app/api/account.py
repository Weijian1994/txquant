from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.db import get_db
from app.models.user import User
from app.models.account import FutureAccount, FutureMode, StockAccount, StockMode, Account
from app.models.position import Position
from app.schemas.common import ApiResponse
from app.schemas.account import FutureAccountPutRequest, FutureAccountTestRequest, StockAccountPutRequest, StockAccountTestRequest
from app.core.deps import get_current_user
from app.core.security import verify_password
from app.core.encrypt import encrypt_account_password, decrypt_account_password
from app.core.operation_log import get_client_ip, log_operation
from app.core.cache import cache
import logging
import asyncio
import threading
import time

logger = logging.getLogger(__name__)

_CONNECT_THROTTLE_SECONDS = 30.0
_last_connect_trigger_ts = 0.0
_connect_trigger_lock = threading.Lock()


def _maybe_trigger_future_connect(executor, *, account_id: str, password: str, is_sim: bool, future_company: str | None = None) -> bool:
    global _last_connect_trigger_ts
    if not account_id:
        return False
    now = time.time()
    with _connect_trigger_lock:
        if now - _last_connect_trigger_ts < _CONNECT_THROTTLE_SECONDS:
            return False
        _last_connect_trigger_ts = now

    def _run():
        try:
            executor.connect(
                account_id=account_id,
                password=password,
                is_sim=is_sim,
                future_company=future_company,
            )
        except Exception as e:
            logger.warning(f"后台连接执行器失败: {e}")

    threading.Thread(target=_run, daemon=True).start()
    return True

# 延迟导入，避免启动时失败
EXECUTOR_AVAILABLE = False
get_executor = None
STOCK_EXECUTOR_AVAILABLE = False
get_stock_executor = None

# 尝试导入执行器
try:
    from executor.future_executor import get_executor
    EXECUTOR_AVAILABLE = True
except Exception as e:
    logger.warning(f"期货执行器导入失败: {e}")

try:
    from executor.stock_executor import get_stock_executor
    STOCK_EXECUTOR_AVAILABLE = True
except Exception as e:
    logger.warning(f"股票执行器导入失败: {e}")

router = APIRouter(prefix="/account", tags=["account"])


@router.get("/summary", response_model=ApiResponse)
async def get_account_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # 总是获取最新的风险度
    from app.core.cache_utils import get_cache, get_cache_key
    risk_degree_sim = get_cache("risk_degree", user_id=user.id, mode="sim") or 0.0
    risk_degree_real = get_cache("risk_degree", user_id=user.id, mode="real") or 0.0
    
    # 基础账户数据
    from app.config import settings
    static_balance = settings.default_initial_balance  # 默认初始资金
    today_realized_pnl = 0.0
    total_floating_pnl_asset = 0.0
    total_floating_pnl_today = 0.0
    tq_position_profit = 0.0
    tq_float_profit = 0.0
    tq_close_profit = 0.0
    use_tq_pnl = False  # 标记是否使用TQSdk的持仓盈亏
    total_open_fee_today = 0.0  # 今日开仓手续费累计

    desired_mode = "sim"
    try:
        fa = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
        if fa and getattr(fa, "mode", None):
            desired_mode = fa.mode.value if hasattr(fa.mode, "value") else str(fa.mode)
    except Exception:
        desired_mode = "sim"

    tqsdk_status = None
    try:
        tqsdk_status = cache.get("service:status:tqsdk")
    except Exception:
        tqsdk_status = None
    
    # 尝试从TQSDK获取账户余额
    if EXECUTOR_AVAILABLE and get_executor:
        try:
            executor = get_executor()
            if executor:
                # 检查执行器是否连接，如果没有连接，尝试连接
                if not executor.connected:
                    logger.info("执行器未连接，尝试连接...")
                    # 首先从数据库获取用户的期货账户配置
                    from app.config import settings

                    future_account_real = db.query(FutureAccount).filter(FutureAccount.user_id == user.id, FutureAccount.mode == FutureMode.real).first()
                    future_account_sim = db.query(FutureAccount).filter(FutureAccount.user_id == user.id, FutureAccount.mode == FutureMode.sim).first()
                    if settings.trading_enabled and future_account_real and future_account_real.account_id:
                        logger.info(f"连接实盘账户: {future_account_real.account_id}")
                        password = decrypt_account_password(future_account_real.password_encrypted) if future_account_real.password_encrypted else ""
                        triggered = _maybe_trigger_future_connect(
                            executor,
                            account_id=future_account_real.account_id,
                            password=password,
                            is_sim=False,
                            future_company=future_account_real.future_company,
                        )
                    else:
                        if future_account_sim and future_account_sim.account_id and future_account_sim.password_encrypted:
                            password = decrypt_account_password(future_account_sim.password_encrypted)
                            account_id = future_account_sim.account_id
                        else:
                            password = settings.future_sim_password
                            account_id = settings.future_sim_account_id
                        logger.info("连接模拟账户")
                        triggered = _maybe_trigger_future_connect(
                            executor,
                            account_id=account_id,
                            password=password,
                            is_sim=True,
                            future_company=None,
                        )
                    if triggered:
                        logger.info("执行器未连接：已在后台触发连接，本次请求返回降级数据")
                    else:
                        logger.info("执行器未连接：跳过后台触发连接（触发频率受限），本次请求返回降级数据")
                
                # 获取账户信息
                if executor.connected:
                    account = await asyncio.to_thread(executor.get_account)
                    if account:
                        # 从TQSDK账户对象中获取静态余额
                        # 注意：不同TQSDK版本或账户类型可能使用不同字段名
                        # balance/static_balance: 静态余额（不包含浮动盈亏）
                        # equity: 总资产（包含浮动盈亏）
                        actual_balance = getattr(account, "balance", getattr(account, "static_balance", None))
                        if actual_balance is not None:
                            static_balance = float(actual_balance)
                            logger.info(f"从TQSDK获取到静态账户余额: {static_balance}")
                        
                        # 直接使用TQSdk提供的今日持仓盈亏（已用昨结算价计算）
                        tq_position_profit = float(getattr(account, "position_profit", 0.0) or 0.0)
                        tq_float_profit = float(getattr(account, "float_profit", 0.0) or 0.0)
                        tq_close_profit = float(getattr(account, "close_profit", 0.0) or 0.0)
                        logger.info(f"TQSdk持仓盈亏: {tq_position_profit}, 浮动盈亏: {tq_float_profit}, 平仓盈亏: {tq_close_profit}")
                        
                        # 如果有TQSdk持仓盈亏，使用它但仍需扣除手续费；否则才用自己计算的
                        # 注意：TQSDK刚连接时可能返回0，需要检查是否有实际持仓
                        # 同时检查 position_profit 和 float_profit，因为不同版本TQSDK可能使用不同字段
                        if tq_position_profit != 0.0 or tq_float_profit != 0.0:
                            # 使用有效的浮动盈亏数据
                            total_floating_pnl_today = tq_float_profit if tq_float_profit != 0 else tq_position_profit
                            use_tq_pnl = True
                        else:
                            # TQSDK返回0，但如果数据库有持仓，使用自己计算的值
                            use_tq_pnl = False
        except Exception as e:
            logger.warning(f"从TQSDK获取账户余额失败: {e}")
    
    # 从PriceServiceV2获取价格数据
    # 从数据库获取持仓
    db_positions = db.query(Position).filter(Position.user_id == user.id).all()

    cached_positions = []
    try:
        from app.core.cache_utils import get_cache_key
        import json
        positions_key = get_cache_key("positions", user_id=user.id)
        raw = cache.hgetall(positions_key) or {}
        for _, v in raw.items():
            if isinstance(v, (bytes, bytearray)):
                v = v.decode("utf-8", errors="ignore")
            if isinstance(v, str):
                try:
                    v = json.loads(v)
                except Exception:
                    continue
            if isinstance(v, dict):
                cached_positions.append(v)
    except Exception:
        cached_positions = []
    
    # 尝试从TQSDK获取持仓
    tq_positions = {}
    import os
    is_testing = ("PYTEST_CURRENT_TEST" in os.environ) or (getattr(settings, "app_env", "dev") == "test")
    if (not is_testing) and EXECUTOR_AVAILABLE and get_executor:
        try:
            executor = get_executor()
            if executor:
                # 获取持仓
                if executor.connected:
                    tq_positions = await asyncio.to_thread(executor.get_positions)
        except Exception as e:
            logger.warning(f"从TQSDK获取持仓失败: {e}")
    
    from app.services.trading_rules import TradingRules
    from datetime import datetime
    now = datetime.now()
    
    # 检查是否是交易时间
    is_trading_time = not TradingRules.is_market_closed()
    
    # 处理数据库持仓
    for r in db_positions:
        r_symbol = r.symbol or ""
        # 提取品种代码 (处理 SHFE.rb2605 -> rb2605)
        symbol = r_symbol.split('.')[1] if '.' in r_symbol else r_symbol
        # 统一方向字符串
        direction = r.direction.value if hasattr(r.direction, 'value') else str(r.direction)
        if direction not in ['long', 'short']:
            direction = 'long'
        
        # 获取实时行情和乘数
        multiplier = TradingRules.get_multiplier(symbol)
        price_data = get_cache("price", symbol=r_symbol) or get_cache("price", symbol=symbol)
        current_price = price_data.get("price") if price_data and isinstance(price_data, dict) else (r.current_price or 0.0)
        
        # 使用实际成交价格（如果存在），否则使用下单价格
        actual_entry_price = getattr(r, 'actual_entry_price', r.entry_price) if getattr(r, 'actual_entry_price', r.entry_price) is not None else r.entry_price
        
        # 计算开仓手续费 (基于名义价值)
        open_fee = TradingRules.calculate_fee(symbol, r.volume, actual_entry_price or 0.0, is_open=True)
        total_open_fee_today += open_fee  # 累计今日开仓手续费
        
        # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
        raw_pnl = 0.0
        if actual_entry_price and current_price:
            if direction == "long":
                raw_pnl = (current_price - actual_entry_price) * r.volume * multiplier
            else:
                raw_pnl = (actual_entry_price - current_price) * r.volume * multiplier
        
        net_unrealized_pnl = raw_pnl - open_fee
        total_floating_pnl_asset += net_unrealized_pnl
        if not use_tq_pnl:
            total_floating_pnl_today += net_unrealized_pnl
        # 当 use_tq_pnl=True 时，不调整 total_floating_pnl_today，因为已经使用了TQSDK的数据

    if (not db_positions) and (not tq_positions) and cached_positions:
        def _valid_price(v):
            try:
                fv = float(v)
                if fv == fv and fv > 0:
                    return fv
            except Exception:
                pass
            return None

        for p in cached_positions:
            symbol = str(p.get("symbol") or "")
            if not symbol:
                continue
            r_symbol = symbol
            if "." not in symbol:
                r_symbol = f"{TradingRules.get_exchange_prefix(symbol)}.{symbol}"
            base_symbol = r_symbol.split(".")[1] if "." in r_symbol else r_symbol
            direction = str(p.get("direction") or "long")
            volume = int(p.get("volume") or 0)
            if volume <= 0:
                continue
            price_data = get_cache("price", symbol=r_symbol) or get_cache("price", symbol=base_symbol)
            current_price = p.get("current_price")
            if price_data and isinstance(price_data, dict) and price_data.get("price"):
                current_price = price_data.get("price")
            current_f = _valid_price(current_price)
            cost = p.get("actual_entry_price") or p.get("entry_price") or 0
            cost_f = _valid_price(cost)
            if not cost_f and price_data and isinstance(price_data, dict):
                cost_f = _valid_price(price_data.get("open"))
            if not current_f or not cost_f:
                continue
            multiplier = TradingRules.get_multiplier(base_symbol)
            raw_pnl = (current_f - cost_f) * volume * multiplier if direction == "long" else (cost_f - current_f) * volume * multiplier
            open_fee = TradingRules.calculate_fee(base_symbol, volume, cost_f, is_open=True)
            total_open_fee_today += open_fee  # 累计今日开仓手续费
            net_unrealized_pnl = raw_pnl - open_fee
            total_floating_pnl_asset += net_unrealized_pnl
            if not use_tq_pnl:
                total_floating_pnl_today += net_unrealized_pnl
            # 当 use_tq_pnl=True 时，不调整 total_floating_pnl_today，因为已经使用了TQSDK的数据

    # 处理TQSDK持仓数据（仅在没有使用TQSdk持仓盈亏时计算）
    if tq_positions and not use_tq_pnl:
        def _valid_price(v):
            try:
                fv = float(v)
                if fv == fv and fv > 0:
                    return fv
            except Exception:
                pass
            return None

        for symbol, pos in tq_positions.items():
            # 提取品种代码 (处理 SHFE.rb2605 -> rb2605)
            tq_symbol = symbol.split('.')[1] if '.' in symbol else symbol
            
            # 处理多头持仓
            pos_long = getattr(pos, 'pos_long', 0)
            if pos_long > 0:
                direction = "long"
                # 获取实时行情和乘数
                multiplier = TradingRules.get_multiplier(tq_symbol)
                price_data = get_cache("price", symbol=symbol) or get_cache("price", symbol=tq_symbol)
                # 优先从价格服务获取最新价格
                current_price = price_data.get("price") if price_data and isinstance(price_data, dict) else 0.0
                # 如果没有价格数据，使用TQSDK的last_price作为后备
                if not current_price and hasattr(pos, 'last_price'):
                    current_price = pos.last_price
                
                # 使用实际成交价格
                if hasattr(pos, 'open_price_long'):
                    actual_entry_price = pos.open_price_long
                elif hasattr(pos, 'position_price'):
                    actual_entry_price = pos.position_price
                else:
                    actual_entry_price = 0.0
                
                volume = pos_long
                
                if volume and volume > 0:
                    current_f = _valid_price(current_price)
                    cost_f = _valid_price(actual_entry_price)

                    if not current_f or not cost_f:
                        if is_trading_time:
                            logger.warning(f"today_pnl skipped: symbol={symbol}, volume={volume}, current={current_f}, cost={cost_f}")
                        continue
                    
                    pnl = (current_f - cost_f) * volume * multiplier
                    
                    # 计算开仓手续费 (基于名义价值)
                    open_fee = TradingRules.calculate_fee(tq_symbol, volume, cost_f, is_open=True)
                    total_open_fee_today += open_fee  # 累计今日开仓手续费
                    
                    # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
                    floating_pnl_for_asset = pnl - open_fee
                    total_floating_pnl_asset += floating_pnl_for_asset
                    total_floating_pnl_today += floating_pnl_for_asset
                    
                    # 调试：记录FG609的详细计算
                    if 'fg' in tq_symbol.lower():
                        logger.info(f"FG609 计算: 当前价格={current_f}, 成本价={cost_f}, 交易量={volume}, 乘数={multiplier}, 原始盈亏={pnl}, 开仓手续费={open_fee}, 净盈亏={floating_pnl_for_asset}")
            
            # 处理空头持仓
            pos_short = getattr(pos, 'pos_short', 0)
            if pos_short > 0:
                direction = "short"
                # 获取实时行情和乘数
                multiplier = TradingRules.get_multiplier(tq_symbol)
                # 调试：记录FG609的乘数
                if 'fg' in tq_symbol.lower():
                    logger.info(f"FG609 乘数: {multiplier}, 交易量: {pos_short}")
                price_data = get_cache("price", symbol=symbol) or get_cache("price", symbol=tq_symbol)
                # 优先从价格服务获取最新价格
                current_price = price_data.get("price") if price_data and isinstance(price_data, dict) else 0.0
                # 如果没有价格数据，使用TQSDK的last_price作为后备
                if not current_price and hasattr(pos, 'last_price'):
                    current_price = pos.last_price
                
                # 使用实际成交价格
                if hasattr(pos, 'open_price_short'):
                    actual_entry_price = pos.open_price_short
                elif hasattr(pos, 'position_price'):
                    actual_entry_price = pos.position_price
                else:
                    actual_entry_price = 0.0
                
                volume = pos_short
                
                if volume and volume > 0:
                    current_f = _valid_price(current_price)
                    cost_f = _valid_price(actual_entry_price)

                    if not current_f or not cost_f:
                        if is_trading_time:
                            logger.warning(f"today_pnl skipped: symbol={symbol}, volume={volume}, current={current_f}, cost={cost_f}")
                        continue
                    
                    pnl = (cost_f - current_f) * volume * multiplier
                    
                    # 计算开仓手续费 (基于名义价值)
                    open_fee = TradingRules.calculate_fee(tq_symbol, volume, cost_f, is_open=True)
                    total_open_fee_today += open_fee  # 累计今日开仓手续费
                    
                    # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
                    floating_pnl_for_asset = pnl - open_fee
                    total_floating_pnl_asset += floating_pnl_for_asset
                    total_floating_pnl_today += floating_pnl_for_asset
                    
                    # 调试：记录FG609的详细计算
                    if 'fg' in tq_symbol.lower():
                        logger.info(f"FG609 空头计算: 当前价格={current_f}, 成本价={cost_f}, 交易量={volume}, 乘数={multiplier}, 原始盈亏={pnl}, 开仓手续费={open_fee}, 净盈亏={floating_pnl_for_asset}")
    
    # 尝试从数据库获取已实现盈亏
    from app.models.account import Account
    account = db.query(Account).filter(Account.user_id == user.id).first()
    db_today_pnl = 0.0
    if account:
        static_balance = account.static_balance or static_balance
        today_realized_pnl = account.realized_pnl or 0.0
        db_today_pnl = account.today_pnl or 0.0

    # 计算当日总盈亏 = 已实现盈亏 + 浮动盈亏
    # 优先使用 TQSDK 的已实现盈亏
    # 如果使用了TQSDK的浮动盈亏数据，则不从数据库的today_pnl倒推（避免缓存中的旧数据导致错误）
    if tq_close_profit != 0:
        effective_realized_pnl = tq_close_profit
    elif not use_tq_pnl and db_today_pnl != 0:
        # 仅在未使用TQSDK数据时，从数据库的 today_pnl 倒推已实现盈亏
        effective_realized_pnl = db_today_pnl - total_floating_pnl_today
    elif use_tq_pnl:
        # 使用TQSDK数据时，直接使用TQSDK的平仓盈亏（今天开仓所以为0）
        effective_realized_pnl = tq_close_profit
    else:
        # 都没有的话，使用数据库中的 realized_pnl
        effective_realized_pnl = today_realized_pnl
    
    # 确保已实现盈亏不会出现不合理的值
    effective_realized_pnl = max(effective_realized_pnl, 0.0) if effective_realized_pnl > 0 else effective_realized_pnl
    
    # 计算当日总盈亏 = 已实现盈亏 + 浮动盈亏
    # 注意：浮动盈亏已经扣除了开仓手续费，所以今日盈亏不需要再扣除
    # 当使用TQSDK数据时，需要手动扣除开仓手续费给浮动盈亏
    if use_tq_pnl:
        total_floating_pnl_today = total_floating_pnl_today - total_open_fee_today
    total_today_pnl = effective_realized_pnl + total_floating_pnl_today
    
    executor_connected = False
    executor_is_real = False
    if EXECUTOR_AVAILABLE and get_executor:
        try:
            executor = get_executor()
            if executor and executor.connected:
                executor_connected = True
                executor_is_real = not executor.is_sim
        except Exception:
            executor_connected = False
            executor_is_real = False

    # 计算总资产
    # 注意：TQSDK的balance/static_balance字段不包含浮动盈亏
    # 实盘：直接使用static_balance（期货公司计算好的）
    # 模拟盘：总资产 = 静态余额 + 浮动盈亏
    if executor_is_real:
        total_asset = static_balance  # 实盘直接使用static_balance
    else:
        total_asset = static_balance + total_floating_pnl_today  # 模拟盘使用计算值

    data_source = "tqsdk" if executor_connected else "local"
    authoritative = bool(executor_connected and ((desired_mode != "real") or executor_is_real))

    if desired_mode == "real" and ((not executor_connected) or (not executor_is_real)):
        note = "实盘未连接：无法获取券商口径资产与持仓盈亏" if not executor_connected else "当前仅连接到模拟盘：显示的是模拟账户数据"
        data_source = "tqsdk" if executor_connected else "local"
        
        data = {
            "total_asset": total_asset if executor_connected else None,
            "static_balance": static_balance if executor_connected else None,
            "today_pnl": total_today_pnl if executor_connected else None,
            "realized_pnl": effective_realized_pnl if executor_connected else None,
            "floating_pnl": total_floating_pnl_today if executor_connected else None,
            "risk_degree_sim": risk_degree_sim,
            "risk_degree_real": risk_degree_real,
            "is_trading_time": is_trading_time,
            "desired_mode": desired_mode,
            "executor_connected": executor_connected,
            "executor_is_real": executor_is_real,
            "tqsdk_status": tqsdk_status,
            "data_source": data_source,
            "authoritative": False,
            "note": note,
        }
        from app.core.cache_utils import set_cache
        set_cache("account", data, user_id=user.id)
        return ApiResponse(code=0, msg="success", data=data)
    
    data = {
        "total_asset": total_asset,  # 实盘=static_balance，模拟盘=static_balance+浮动盈亏
        "static_balance": static_balance,  # 静态余额 = TQSDK的balance（不包含浮动盈亏）
        "today_pnl": total_today_pnl,  # 今日总盈亏 = 已实现 + 浮动
        "realized_pnl": effective_realized_pnl,  # 平仓盈亏
        "floating_pnl": total_floating_pnl_today,  # 今日浮动盈亏（持仓盈亏）
        "risk_degree_sim": risk_degree_sim,
        "risk_degree_real": risk_degree_real,
        "is_trading_time": is_trading_time,
        "desired_mode": desired_mode,
        "executor_connected": executor_connected,
        "executor_is_real": executor_is_real,
        "tqsdk_status": tqsdk_status,
        "data_source": data_source,
        "authoritative": authoritative,
    }
    
    # 缓存实时计算结果
    from app.core.cache_utils import set_cache
    set_cache("account", data, user_id=user.id)
    
    return ApiResponse(
        code=0,
        msg="success",
        data=data,
    )


@router.get("/future", response_model=ApiResponse)
async def get_future_account(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Getting future account for user {user.id}")
    # 尝试从缓存获取
    cache_key = f"account:future:{user.id}"
    cached_data = cache.get(cache_key)
    if cached_data:
        logger.debug(f"Cache hit for future account: {user.id}")
        return ApiResponse(code=0, msg="success", data=cached_data)
    
    row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
    if not row:
        logger.debug(f"No future account found for user {user.id}, returning default")
        data = {"account_id": "", "future_company": None, "ctp_app_id": None, "ctp_auth_code": None, "mode": "sim"}
        # 缓存1小时
        cache.set(cache_key, data, expire=3600)
        return ApiResponse(code=0, msg="success", data=data)
    data = {
        "account_id": row.account_id,
        "future_company": row.future_company,
        "ctp_app_id": row.ctp_app_id,
        "ctp_auth_code": row.ctp_auth_code,
        "mode": row.mode.value,
    }
    # 缓存1小时
    cache.set(cache_key, data, expire=3600)
    logger.debug(f"Returning future account for user {user.id}")
    return ApiResponse(
        code=0,
        msg="success",
        data=data,
    )


@router.put("/future", response_model=ApiResponse)
async def put_future_account(
    body: FutureAccountPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Saving future account for user {user.id}")
    try:
        if not verify_password(body.login_pwd, user.password_hash):
            logger.warning(f"Password verification failed for user {user.id}")
            return ApiResponse(code=1003, msg="密码错误", data=None)
        
        encrypted = encrypt_account_password(body.password)
        row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
        if not row:
            logger.debug(f"Creating new future account for user {user.id}")
            row = FutureAccount(
                    user_id=user.id,
                    account_id=body.account_id,
                    password_encrypted=encrypted,
                    future_company=body.future_company,
                    ctp_app_id=body.ctp_app_id,
                    ctp_auth_code=body.ctp_auth_code,
                    mode=FutureMode(body.mode) if body.mode in ("sim", "real") else FutureMode.sim,
                )
            db.add(row)
        else:
            logger.debug(f"Updating existing future account for user {user.id}")
            row.account_id = body.account_id
            row.password_encrypted = encrypted
            row.future_company = body.future_company
            row.ctp_app_id = body.ctp_app_id
            row.ctp_auth_code = body.ctp_auth_code
            row.mode = FutureMode(body.mode) if body.mode in ("sim", "real") else FutureMode.sim
        db.commit()
        
        # 清除缓存
        cache.delete(f"account:future:{user.id}")
        # 清除dashboard缓存，确保状态更新
        cache.delete(f"dashboard:data:{user.id}")
        # 清除相关的缓存模式
        from app.core.cache_utils import delete_cache
        delete_cache("dashboard", user_id=user.id)
        logger.debug(f"Cache cleared for future account and dashboard: {user.id}")
        
        log_operation(db, user.id, "save_future_account", {"account_id": body.account_id, "mode": body.mode}, get_client_ip(request))
        logger.debug(f"Future account saved successfully for user {user.id}")
        return ApiResponse(code=0, msg="success")
    except ValueError as e:
        logger.warning(f"Value error saving future account: {e}")
        return ApiResponse(code=1004, msg=str(e), data=None)
    except Exception as e:
        logger.error(f"保存期货账户失败: {e}")
        return ApiResponse(code=1005, msg="保存失败，请稍后重试", data=None)


@router.post("/future/test", response_model=ApiResponse)
def test_future_account(body: FutureAccountTestRequest):
    logger.debug(f"Testing future account connection: {body.account_id}")
    try:
        if not EXECUTOR_AVAILABLE or not get_executor:
            logger.warning("Executor not available for future account test")
            return ApiResponse(code=1005, msg="执行器不可用", data={"connected": False})
        
        # 记录CTP参数（供未来扩展使用）
        logger.debug(f"测试连接CTP参数 - App ID: {body.ctp_app_id}, Auth Code: {body.ctp_auth_code}, Future Company: {body.future_company}")
        
        executor = get_executor()
        try:
            logger.debug(f"Connecting to future account: {body.account_id}, mode: {body.mode}, company: {body.future_company}")
            connected = executor.connect(body.account_id, body.password, is_sim=(body.mode == "sim"), future_company=body.future_company)
            if connected:
                logger.debug(f"Successfully connected to future account: {body.account_id}")
                try:
                    account = executor.get_account()
                    if account:
                        logger.debug(f"Successfully retrieved account information for: {body.account_id}")
                        return ApiResponse(
                            code=0,
                            msg="连接成功",
                            data={"connected": True, "balance": account.balance}
                        )
                except Exception as e:
                    logger.warning(f"Failed to retrieve account information: {e}")
                return ApiResponse(code=0, msg="连接成功", data={"connected": True})
            else:
                logger.warning(f"Failed to connect to future account: {body.account_id}")
                return ApiResponse(code=1005, msg="连接失败，请检查账号密码", data={"connected": False})
        except Exception as e:
            logger.error(f"测试连接异常: {e}")
            return ApiResponse(code=1005, msg=f"连接异常: {str(e)}", data={"connected": False})
    except ValueError as e:
        logger.warning(f"Value error testing future account: {e}")
        return ApiResponse(code=1004, msg=str(e), data={"connected": False})
    except Exception as e:
        logger.error(f"测试期货账户失败: {e}")
        return ApiResponse(code=1005, msg="测试失败，请稍后重试", data={"connected": False})


@router.get("/stock", response_model=ApiResponse)
async def get_stock_account(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Getting stock account for user {user.id}")
    # 尝试从缓存获取
    cache_key = f"account:stock:{user.id}"
    cached_data = cache.get(cache_key)
    if cached_data and isinstance(cached_data, dict) and cached_data.get("account_id"):
        logger.debug(f"Cache hit for stock account: {user.id}")
        return ApiResponse(code=0, msg="success", data=cached_data)
    
    row = db.query(StockAccount).filter(StockAccount.user_id == user.id).first()
    if not row:
        logger.debug(f"No stock account found for user {user.id}, returning default")
        data = {"account_id": "", "broker_id": None, "mode": "sim"}
        return ApiResponse(code=0, msg="success", data=data)
    data = {
        "account_id": row.account_id,
        "broker_id": row.broker_id,
        "mode": row.mode.value,
    }
    logger.debug(f"Returning stock account for user {user.id}")
    return ApiResponse(
        code=0,
        msg="success",
        data=data,
    )


@router.put("/stock", response_model=ApiResponse)
async def put_stock_account(
    body: StockAccountPutRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    logger.debug(f"Saving stock account for user {user.id}")
    try:
        if not verify_password(body.login_pwd, user.password_hash):
            logger.warning(f"Password verification failed for user {user.id}")
            return ApiResponse(code=1003, msg="密码错误", data=None)
        
        encrypted = encrypt_account_password(body.password)
        row = db.query(StockAccount).filter(StockAccount.user_id == user.id).first()
        if not row:
            logger.debug(f"Creating new stock account for user {user.id}")
            row = StockAccount(
                user_id=user.id,
                account_id=body.account_id,
                password_encrypted=encrypted,
                broker_id=body.broker_id,
                mode=StockMode(body.mode) if body.mode in ("sim", "real") else StockMode.sim,
            )
            db.add(row)
        else:
            logger.debug(f"Updating existing stock account for user {user.id}")
            row.account_id = body.account_id
            row.password_encrypted = encrypted
            row.broker_id = body.broker_id
            row.mode = StockMode(body.mode) if body.mode in ("sim", "real") else StockMode.sim
        db.commit()
        
        # 清除缓存
        cache.delete(f"account:stock:{user.id}")
        logger.debug(f"Cache cleared for stock account: {user.id}")
        
        log_operation(db, user.id, "save_stock_account", {"account_id": body.account_id, "mode": body.mode}, get_client_ip(request))
        logger.debug(f"Stock account saved successfully for user {user.id}")
        return ApiResponse(code=0, msg="success")
    except ValueError as e:
        logger.warning(f"Value error saving stock account: {e}")
        return ApiResponse(code=1004, msg=str(e), data=None)
    except Exception as e:
        logger.error(f"保存股票账户失败: {e}")
        return ApiResponse(code=1005, msg="保存失败，请稍后重试", data=None)


@router.post("/stock/test", response_model=ApiResponse)
def test_stock_account(body: StockAccountTestRequest):
    logger.debug(f"Testing stock account connection: {body.account_id}, broker: {body.broker_id}")
    try:
        if not STOCK_EXECUTOR_AVAILABLE or not get_stock_executor:
            logger.warning("Executor not available for stock account test")
            return ApiResponse(code=1005, msg="执行器不可用", data={"connected": False})
        
        executor = get_stock_executor()
        try:
            logger.debug(f"Connecting to stock account: {body.account_id}, broker: {body.broker_id}")
            # 测试连接时使用实盘模式，验证用户提供的账号和密码
            connected = executor.connect(body.account_id, body.password, is_sim=False, broker_id=body.broker_id)
            if connected:
                logger.debug(f"Successfully connected to stock account: {body.account_id}")
                try:
                    account = executor.get_account()
                    if account:
                        logger.debug(f"Successfully retrieved account information for: {body.account_id}")
                        return ApiResponse(
                            code=0,
                            msg="连接成功",
                            data={"connected": True, "balance": account["balance"]}
                        )
                except Exception as e:
                    logger.warning(f"Failed to retrieve account information: {e}")
                return ApiResponse(code=0, msg="连接成功", data={"connected": True})
            else:
                logger.warning(f"Failed to connect to stock account: {body.account_id}")
                return ApiResponse(code=1005, msg="连接失败，请检查账号密码", data={"connected": False})
        except Exception as e:
            logger.error(f"测试连接异常: {e}")
            return ApiResponse(code=1005, msg=f"连接异常: {str(e)}", data={"connected": False})
    except ValueError as e:
        logger.warning(f"Value error testing stock account: {e}")
        return ApiResponse(code=1004, msg=str(e), data={"connected": False})
    except Exception as e:
        logger.error(f"测试股票账户失败: {e}")
        return ApiResponse(code=1005, msg="测试失败，请稍后重试", data={"connected": False})


@router.delete("/future", response_model=ApiResponse)
async def delete_future_account(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除期货账户绑定"""
    logger.debug(f"Deleting future account for user {user.id}")
    try:
        row = db.query(FutureAccount).filter(FutureAccount.user_id == user.id).first()
        if row:
            logger.debug(f"Found future account for user {user.id}, deleting")
            db.delete(row)
            db.commit()
            # 清除缓存
            cache.delete(f"account:future:{user.id}")
            # 清除dashboard缓存，确保状态更新
            cache.delete(f"dashboard:data:{user.id}")
            # 清除相关的缓存模式
            from app.core.cache_utils import delete_cache
            delete_cache("dashboard", user_id=user.id)
            logger.debug(f"Future account deleted successfully for user {user.id}")
            log_operation(db, user.id, "delete_future_account", {}, get_client_ip(request))
        else:
            logger.debug(f"No future account found for user {user.id}")
        return ApiResponse(code=0, msg="success")
    except Exception as e:
        logger.error(f"删除期货账户失败: {e}")
        return ApiResponse(code=1005, msg="删除失败，请稍后重试", data=None)


@router.delete("/stock", response_model=ApiResponse)
async def delete_stock_account(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """删除股票账户绑定"""
    logger.debug(f"Deleting stock account for user {user.id}")
    try:
        row = db.query(StockAccount).filter(StockAccount.user_id == user.id).first()
        if row:
            logger.debug(f"Found stock account for user {user.id}, deleting")
            db.delete(row)
            db.commit()
            # 清除缓存
            cache.delete(f"account:stock:{user.id}")
            # 清除dashboard缓存，确保状态更新
            cache.delete(f"dashboard:data:{user.id}")
            # 清除相关的缓存模式
            from app.core.cache_utils import delete_cache
            delete_cache("dashboard", user_id=user.id)
            logger.debug(f"Stock account deleted successfully for user {user.id}")
            log_operation(db, user.id, "delete_stock_account", {}, get_client_ip(request))
        else:
            logger.debug(f"No stock account found for user {user.id}")
        return ApiResponse(code=0, msg="success")
    except Exception as e:
        logger.error(f"删除股票账户失败: {e}")
        return ApiResponse(code=1005, msg="删除失败，请稍后重试", data=None)
