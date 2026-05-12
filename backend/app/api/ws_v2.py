"""
WebSocket V2：从 Redis 读取数据，支持并发广播

核心优化：
1. 从 Redis 读取行情数据，不再查数据库
2. 并发广播，提升多连接时的性能
3. 无连接时停止数据推送，减少资源占用
"""
import json
import asyncio
import time
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Dict, List, Set, Optional
import logging

from app.core.security import decode_access_token
from app.core.cache import cache
from app.core.websocket_monitor import websocket_monitor
from app.core.cache_utils import get_cache_key, get_cache
from app.api.account import get_account_summary
from app.core.deps import get_db
from app.db import SessionLocal
from app.models.user import User
from app.services.trading_rules import TradingRules

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])

# 连接管理
connections: Dict[int, Set[WebSocket]] = {}
MAX_CONNECTIONS_PER_USER = 10  # 每用户最大连接数，从5增加到10
MAX_TOTAL_CONNECTIONS = 200  # 总最大连接数，从100增加到200
DATA_UPDATE_INTERVAL = 1.0  # 优化频率：每1秒更新一次，接近专业期货软件水平
DATA_UPDATE_INTERVAL_AFTER_MARKET = 15  # 收盘后更新频率：15秒更新一次

# 系统负载阈值
CPU_LOAD_THRESHOLD = 80.0  # CPU负载阈值（百分比）
MEMORY_LOAD_THRESHOLD = 95.0  # 内存负载阈值（百分比）

# 动态连接数调整
MIN_CONNECTIONS_PER_USER = 2  # 每用户最小连接数
MIN_TOTAL_CONNECTIONS = 50  # 总最小连接数

# 网络连接超时设置
WEBSOCKET_TIMEOUT = 30.0  # WebSocket连接超时时间（秒）
HEARTBEAT_INTERVAL = 10.0  # 心跳间隔（秒）
MAX_HEARTBEAT_FAILURES = 3  # 最大心跳失败次数

# 数据同步重试设置
MAX_DATA_SYNC_RETRIES = 3  # 数据同步最大重试次数
DATA_SYNC_RETRY_DELAY = 0.5  # 数据同步重试延迟（秒）

# 并发处理设置
MAX_CONCURRENT_DATA_FETCH = 50  # 最大并发数据获取数
MAX_CONCURRENT_BROADCAST = 100  # 最大并发广播数

# 全局更新任务
_update_task: Optional[asyncio.Task] = None
_last_zero_pnl_log: Dict[int, float] = {}
_user_seq: Dict[int, int] = {}
_last_good_account: Dict[int, dict] = {}


def _valid_price(v):
    """验证价格是否有效"""
    try:
        fv = float(v)
        if fv == fv and fv > 0:
            return fv
    except Exception:
        pass
    return None



def _next_seq(user_id: int) -> int:
    _user_seq[user_id] = _user_seq.get(user_id, 0) + 1
    return _user_seq[user_id]


def _normalize_account_data(account_data: dict, is_trading_time: bool) -> dict | None:
    try:
        static_balance = float(account_data["static_balance"])
        floating_pnl = float(account_data.get("floating_pnl", 0.0) or 0.0)
        realized_pnl = float(account_data.get("realized_pnl", 0.0) or 0.0)
        today_pnl = float(account_data.get("today_pnl", 0.0) or 0.0)
        # 总资产已经由account.py计算好：total_asset = static_balance + floating_pnl
        total_asset = float(account_data.get("total_asset", static_balance + floating_pnl))
        risk_degree_sim = float(account_data.get("risk_degree_sim", 0.0) or 0.0)
        risk_degree_real = float(account_data.get("risk_degree_real", 0.0) or 0.0)

        if not (static_balance > 0):
            return None
    except Exception:
        return None

    return {
        "total_asset": total_asset,
        "today_pnl": today_pnl,
        "static_balance": static_balance,
        "realized_pnl": realized_pnl,
        "floating_pnl": floating_pnl,
        "risk_degree_sim": risk_degree_sim,
        "risk_degree_real": risk_degree_real,
        "is_trading_time": is_trading_time,
        "stale": False,
    }


async def stop_periodic_data_update():
    """停止定期更新任务（用于优雅关闭）"""
    global _update_task
    if _update_task and not _update_task.done():
        logger.info("正在停止 WebSocket 定期更新任务...")
        _update_task.cancel()
        try:
            await _update_task
        except asyncio.CancelledError:
            pass
        _update_task = None
        logger.info("WebSocket 定期更新任务已停止")


def get_user_id_from_token(token: str) -> int | None:
    """从 Token 解析用户 ID"""
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        return None
    try:
        return int(payload["sub"])
    except (ValueError, TypeError):
        return None


def is_market_closed() -> bool:
    """判断当前是否处于收盘时间（转发到 TradingRules）"""
    return TradingRules.is_market_closed()


def get_system_load() -> dict:
    """获取当前系统负载情况
    
    返回包含CPU和内存使用率的字典
    """
    try:
        import psutil
        # 获取CPU使用率
        cpu_percent = psutil.cpu_percent(interval=0.1)
        # 获取内存使用率
        memory = psutil.virtual_memory()
        memory_percent = memory.percent
        
        return {
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent
        }
    except Exception as e:
        logger.error(f"获取系统负载失败: {e}")
        return {
            "cpu_percent": 0.0,
            "memory_percent": 0.0
        }


def get_current_max_connections() -> tuple:
    """根据系统负载动态调整最大连接数
    
    返回 (max_connections_per_user, max_total_connections)
    """
    # 获取当前系统负载
    load = get_system_load()
    cpu_percent = load["cpu_percent"]
    memory_percent = load["memory_percent"]
    
    # 计算负载因子（0-1之间）
    cpu_factor = min(cpu_percent / CPU_LOAD_THRESHOLD, 1.0)
    memory_factor = min(memory_percent / MEMORY_LOAD_THRESHOLD, 1.0)
    # 取两者的最大值作为最终负载因子
    load_factor = max(cpu_factor, memory_factor)
    
    # 根据负载因子调整连接数
    # 负载越高，连接数越少
    adjusted_per_user = int(MAX_CONNECTIONS_PER_USER * (1 - load_factor) + MIN_CONNECTIONS_PER_USER)
    adjusted_total = int(MAX_TOTAL_CONNECTIONS * (1 - load_factor) + MIN_TOTAL_CONNECTIONS)
    
    # 确保不低于最小值
    adjusted_per_user = max(adjusted_per_user, MIN_CONNECTIONS_PER_USER)
    adjusted_total = max(adjusted_total, MIN_TOTAL_CONNECTIONS)
    
    logger.debug(f"系统负载: CPU={cpu_percent:.1f}%, 内存={memory_percent:.1f}%，调整后每用户最大连接数: {adjusted_per_user}, 总最大连接数: {adjusted_total}")
    
    return (adjusted_per_user, adjusted_total)


async def broadcast_to_user(user_id: int, messages: List[dict]):
    """并发广播消息给用户所有连接"""
    if user_id not in connections:
        return
    
    # 获取用户的所有连接
    user_connections = list(connections[user_id])
    if not user_connections:
        return
    
    # 并发发送，使用Semaphore限制并发数
    async def send_to_connection(ws: WebSocket):
        try:
            # 检查连接状态
            if ws.client_state != 1:  # 1 = CONNECTED
                return ws
            
            # 发送消息，添加超时处理
            for message in messages:
                try:
                    # 30秒超时
                    await asyncio.wait_for(ws.send_json(message), timeout=30.0)
                except asyncio.TimeoutError:
                    logger.error(f"发送消息超时: {message}")
                    return ws
        except Exception as e:
            logger.debug(f"发送消息失败: {e}")
            # 标记为待移除
            return ws
        return None
    
    # 使用Semaphore限制并发数
    broadcast_semaphore = asyncio.Semaphore(MAX_CONCURRENT_BROADCAST)
    
    async def limited_send(ws: WebSocket):
        async with broadcast_semaphore:
            return await send_to_connection(ws)
    
    # 并发执行所有发送
    results = await asyncio.gather(
        *[limited_send(ws) for ws in user_connections],
        return_exceptions=True
    )
    
    # 清理失效连接
    failed_connections = [r for r in results if r is not None]
    for ws in failed_connections:
        if ws in connections[user_id]:
            connections[user_id].discard(ws)
            websocket_monitor.remove_connection(user_id)
    
    # 如果用户没有连接了，删除该用户
    if not connections[user_id]:
        del connections[user_id]
        logger.info(f"用户 {user_id} 的所有连接已断开")


def _calculate_hold_time(created_at_str: Optional[str]) -> str:
    """计算持仓时间字符串"""
    if not created_at_str:
        return "未知"
    try:
        from datetime import datetime
        created_at = datetime.fromisoformat(created_at_str.replace('Z', '+00:00'))
        delta = datetime.now() - created_at
        
        days = delta.days
        hours, remainder = divmod(delta.seconds, 3600)
        minutes, _ = divmod(remainder, 60)
        
        if days > 0:
            return f"{days}天{hours}小时"
        elif hours > 0:
            return f"{hours}小时{minutes}分"
        else:
            return f"{minutes}分钟"
    except Exception:
        return "未知"


async def get_user_data_from_cache(user_id: int) -> tuple:
    """从缓存或数据库获取用户数据"""
    logger.debug(f"开始获取用户 {user_id} 的数据")
    try:
        db = next(get_db())
        logger.debug(f"获取数据库连接: {db}")
        account_data = None
        try:
            # 从数据库中查询实际的User对象
            user = db.query(User).filter(User.id == user_id).first()
            if not user:
                logger.warning(f"用户 {user_id} 不存在")
            else:
                logger.debug(f"获取到用户对象: {user.id}")
                # 调用 get_account_summary 函数获取最新的账户数据
                logger.debug("准备调用get_account_summary")
                response = await get_account_summary(db=db, user=user)
                logger.debug(f"get_account_summary返回值: {response}")
                if getattr(response, "code", None) == 0 and getattr(response, "data", None):
                    account_data = response.data
                    logger.debug(f"从get_account_summary获取到完整账户数据: {account_data}")
                else:
                    logger.warning(f"从get_account_summary获取账户数据失败，code: {getattr(response, 'code', '未知')}, data: {getattr(response, 'data', '未知')}")
        except Exception as e:
            logger.error(f"调用get_account_summary异常: {e}")
            import traceback
            logger.error(f"异常堆栈: {traceback.format_exc()}")
        finally:
            if db:
                db.close()

        if not isinstance(account_data, dict):
            cached_account = get_cache("account", user_id=user_id)
            if isinstance(cached_account, dict):
                account_data = cached_account
        
        positions_key = get_cache_key("positions", user_id=user_id)
        positions_data = cache.hgetall(positions_key)
        logger.debug(f"从Redis获取持仓数据: {positions_data}")
        
        # 尝试从TQSDK获取实际持仓数据
        tq_positions = {}
        try:
            from executor.future_executor import get_executor
            executor = get_executor()
            if executor and executor.connected:
                tq_positions = executor.get_positions()
                logger.debug(f"从TQSDK获取到实际持仓数据: {len(tq_positions)} 个持仓")
        except Exception as e:
            logger.warning(f"从TQSDK获取持仓失败: {e}")
        
        # 如果TQSDK没有数据，从Redis缓存获取
        if not tq_positions and not positions_data:
            logger.debug("TQSDK和Redis都无持仓数据，尝试从数据库查询")
            try:
                from app.models.position import Position
                db = SessionLocal()
                try:
                    db_positions = db.query(Position).filter(Position.user_id == user_id).all()
                    if db_positions:
                        logger.info(f"从数据库获取到 {len(db_positions)} 条持仓记录")
                        from datetime import datetime
                        now = datetime.now()
                        for db_pos in db_positions:
                            # 判断是否为今日开仓
                            is_today = False
                            if db_pos.created_at:
                                is_today = db_pos.created_at.date() == now.date()
                            pos_dict = {
                                "id": db_pos.id,
                                "symbol": db_pos.symbol,
                                "volume": db_pos.volume,
                                "direction": db_pos.direction,
                                "entry_price": db_pos.entry_price or 0,
                                "actual_entry_price": db_pos.actual_entry_price or db_pos.entry_price or 0,
                                "current_price": db_pos.current_price or 0,
                                "mode": db_pos.mode or "sim",
                                "market": db_pos.market or ("stock" if len(db_pos.symbol or "") == 6 and (db_pos.symbol or "").isdigit() else "future"),
                                "created_at": db_pos.created_at.isoformat() if db_pos.created_at else None,
                                "updated_at": db_pos.updated_at.isoformat() if db_pos.updated_at else None,
                                "is_today": is_today
                            }
                            # 存入Redis缓存，设置过期时间为10分钟
                            pos_key = f"position:{db_pos.id}"
                            cache.hset(positions_key, pos_key, pos_dict)
                            # 设置整体缓存的过期时间
                            cache.expire(positions_key, 600)
                        # 重新获取Redis缓存
                        positions_data = cache.hgetall(positions_key)
                        logger.debug(f"从数据库同步后，Redis持仓数据: {positions_data}")
                finally:
                    db.close()
            except Exception as db_e:
                logger.error(f"从数据库获取持仓失败: {db_e}")
        
        # 合并同品种持仓逻辑
        merged_map = {}
        from datetime import datetime
        import json
        now = datetime.now()
        
        # 优先使用TQSDK的实际持仓数据
        if tq_positions:
            logger.debug("使用TQSDK实际持仓数据")
            for symbol, pos in tq_positions.items():
                # 提取品种代码 (处理 SHFE.rb2605 -> rb2605)，统一转为小写以保持一致性
                tq_symbol = (symbol.split('.')[1] if '.' in symbol else symbol).lower()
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
                
                # 处理多头持仓
                pos_long = getattr(pos, 'pos_long', 0)
                if pos_long > 0:
                    direction = "long"
                    # 获取实时行情和乘数
                    multiplier = TradingRules.get_multiplier(tq_symbol)
                    # 优先从价格服务获取最新价格
                    price_key = get_cache_key("price", symbol=symbol)
                    price_data = cache.get(price_key) or cache.get(get_cache_key("price", symbol=tq_symbol))
                    current_price = price_data.get("price") if (price_data and isinstance(price_data, dict)) else 0.0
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
                            continue
                        
                        # 计算开仓手续费 (基于名义价值)
                        open_fee = TradingRules.calculate_fee(tq_symbol, volume, cost_f, is_open=True)
                        logger.info(f"计算{symbol}手续费: 手数={volume}, 价格={cost_f}, 手续费={open_fee}")
                        
                        # 计算盈亏
                        pnl = (current_f - cost_f) * volume * multiplier
                        
                        # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
                        net_unrealized_pnl = pnl - open_fee
                        floating_pnl_for_asset = pnl - open_fee
                        floating_pnl_for_today = pnl - open_fee

                        # 唯一键：品种 + 方向 + 模式
                        key = f"{tq_symbol}_{direction}_real"
                        
                        if key not in merged_map:
                            merged_map[key] = {
                                "symbol": tq_symbol,
                                "direction": direction,
                                "volume": volume,
                                "entry_price_sum": cost_f * volume,
                                "current_price": current_f,
                                "unrealized_pnl": net_unrealized_pnl,
                                "floating_pnl_for_asset": floating_pnl_for_asset,
                                "floating_pnl_for_today": floating_pnl_for_today,
                                "fee": open_fee,
                                "market": "future",
                                "mode": "real",
                                "created_at": now,
                                "is_today": True,
                                "merged_ids": [symbol],
                                "margin_sum": TradingRules.calculate_margin(tq_symbol, volume, cost_f)
                            }
                
                # 处理空头持仓
                pos_short = getattr(pos, 'pos_short', 0)
                if pos_short > 0:
                    direction = "short"
                    # 获取实时行情和乘数
                    multiplier = TradingRules.get_multiplier(tq_symbol)
                    # 优先从价格服务获取最新价格
                    price_key = get_cache_key("price", symbol=symbol)
                    price_data = cache.get(price_key) or cache.get(get_cache_key("price", symbol=tq_symbol))
                    current_price = price_data.get("price") if (price_data and isinstance(price_data, dict)) else 0.0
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
                            continue
                        
                        # 计算开仓手续费 (基于名义价值)
                        open_fee = TradingRules.calculate_fee(tq_symbol, volume, cost_f, is_open=True)
                        logger.info(f"计算{symbol}手续费: 手数={volume}, 价格={cost_f}, 手续费={open_fee}")
                        
                        # 计算盈亏
                        pnl = (cost_f - current_f) * volume * multiplier
                        
                        # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
                        net_unrealized_pnl = pnl - open_fee
                        floating_pnl_for_asset = pnl - open_fee
                        floating_pnl_for_today = pnl - open_fee

                        # 唯一键：品种 + 方向 + 模式
                        key = f"{tq_symbol}_{direction}_real"
                        
                        if key not in merged_map:
                            merged_map[key] = {
                                "symbol": tq_symbol,
                                "direction": direction,
                                "volume": volume,
                                "entry_price_sum": cost_f * volume,
                                "current_price": current_f,
                                "unrealized_pnl": net_unrealized_pnl,
                                "floating_pnl_for_asset": floating_pnl_for_asset,
                                "floating_pnl_for_today": floating_pnl_for_today,
                                "fee": open_fee,
                                "market": "future",
                                "mode": "real",
                                "created_at": now,
                                "is_today": True,
                                "merged_ids": [symbol],
                                "margin_sum": TradingRules.calculate_margin(tq_symbol, volume, cost_f)
                            }
        else:
            # 如果没有TQSDK数据，使用Redis缓存数据
            logger.debug("使用Redis缓存持仓数据")
            # 批量获取价格数据以优化性能
            symbols_to_fetch = set()
            for raw_pos_data in positions_data.values():
                pos_data = raw_pos_data
                if isinstance(pos_data, (bytes, bytearray)):
                    try:
                        pos_data = pos_data.decode("utf-8")
                    except Exception:
                        continue
                if isinstance(pos_data, str):
                    try:
                        pos_data = json.loads(pos_data)
                    except json.JSONDecodeError:
                        continue
                if isinstance(pos_data, dict):
                    symbol = pos_data.get("symbol", "")
                    if symbol:
                        symbols_to_fetch.add(symbol)
                        if '.' in symbol:
                            symbols_to_fetch.add(symbol.split('.')[-1])
            
            # 批量获取价格
            price_map = {}
            for s in symbols_to_fetch:
                price_key = get_cache_key("price", symbol=s)
                p_data = cache.get(price_key)
                if not p_data:
                    legacy = cache.get(f"price:{s}")
                    if legacy:
                        p_data = legacy
                        try:
                            from app.core.cache_utils import set_cache
                            if isinstance(legacy, dict) and "price" in legacy:
                                set_cache("price", legacy, symbol=s)
                            else:
                                set_cache("price", {"price": legacy, "timestamp": 0, "source": "LEGACY", "symbol": s}, symbol=s)
                        except Exception:
                            pass
                if p_data:
                    price_map[s] = p_data
            
            for pos_id, raw_pos_data in positions_data.items():
                pos_data = raw_pos_data
                if isinstance(pos_data, (bytes, bytearray)):
                    try:
                        pos_data = pos_data.decode("utf-8")
                    except Exception:
                        continue
                if isinstance(pos_data, str):
                    try:
                        pos_data = json.loads(pos_data)
                    except json.JSONDecodeError:
                        continue
                if isinstance(pos_data, dict):
                    symbol = pos_data.get("symbol", "")
                    entry_price = pos_data.get("entry_price", 0)
                    actual_entry_price = pos_data.get("actual_entry_price", 0)
                    volume = pos_data.get("volume", 0)
                    direction_raw = pos_data.get("direction", "long")
                    direction = "long" if direction_raw in ["long", 1, "1"] else "short"
                    mode = pos_data.get("mode", "sim")
                    created_at_str = pos_data.get("created_at")
                    
                    # 唯一键：品种 + 方向 + 模式
                    # 处理 symbol 格式 (SHFE.rb2605 -> rb2605)
                    symbol_code = (symbol.split('.')[-1] if '.' in symbol else symbol).lower()
                    # 对于CZCE品种，将3位年份格式(如 ur609)转换为4位年份格式(如 ur2609)
                    import re
                    match = re.match(r'^([a-zA-Z]+)(\d{3})$', symbol_code)
                    if match:
                        prefix = match.group(1)
                        year_digits = match.group(2)
                        exchange = TradingRules.get_exchange_prefix(symbol_code)
                        if exchange == 'CZCE':
                            month = int(year_digits[-2:])
                            if 1 <= month <= 12:
                                year = '2' + year_digits[0]
                                symbol_code = f"{prefix}{year}{year_digits[-2:]}"
                    key = f"{symbol_code}_{direction}_{mode}"
                    
                    # 从预取的 price_map 获取最新价格
                    # 兼容多种 Key 格式：全代码、简洁代码、以及各种变体
                    price_data = price_map.get(symbol) or price_map.get(symbol_code)
                    if not price_data and '.' in symbol:
                        # 尝试前缀和后缀
                        parts = symbol.split('.')
                        for p in parts:
                            if p in price_map:
                                price_data = price_map[p]
                                break
                    
                    latest_price = _valid_price(price_data.get("price")) if (price_data and isinstance(price_data, dict)) else None
                    open_price = _valid_price(price_data.get("open")) if (price_data and isinstance(price_data, dict)) else None
                    current_price = latest_price or _valid_price(pos_data.get("current_price")) or None
                    entry_f = _valid_price(entry_price)
                    actual_entry_f = _valid_price(actual_entry_price)
                    is_trading_time = not TradingRules.is_market_closed()
                    cost_price = actual_entry_f or entry_f or (open_price if (open_price and is_trading_time) else None)
                    
                    # 判断资产类型
                    is_stock = False
                    if len(symbol_code) == 6 and symbol_code.isdigit():
                        is_stock = True
                    
                    # 期货市场标记
                    market = pos_data.get("market", "future")
                    if is_stock:
                        market = "stock"

                    # 判断是否为今日开仓
                    is_today_open = False
                    if created_at_str:
                        try:
                            if 'Z' in created_at_str:
                                created_at = datetime.fromisoformat(created_at_str.replace('Z', '+00:00'))
                            else:
                                created_at = datetime.fromisoformat(created_at_str)
                            if created_at.date() == now.date():
                                is_today_open = True
                        except Exception:
                            created_at = None
                    else:
                        created_at = None

                    # 计算乘数
                    multiplier = TradingRules.get_multiplier(symbol_code)
                    
                    # 计算开仓手续费 (基于名义价值)
                    open_fee = TradingRules.calculate_fee(symbol_code, volume, cost_price or 0.0, is_open=True)
                    
                    # 计算最新盈亏
                    unrealized_pnl = 0.0
                    if current_price and cost_price:
                        if direction == "long" or direction == 1:
                            unrealized_pnl = (current_price - cost_price) * volume * multiplier
                        else:
                            unrealized_pnl = (cost_price - current_price) * volume * multiplier

                    # 浮动盈亏只扣除开仓手续费，不扣除平仓手续费
                    net_unrealized_pnl = unrealized_pnl - open_fee
                    
                    # 账户层面的 total_floating_pnl 计算
                    # 总资产扣除开仓手续费，今日盈亏也扣除开仓手续费
                    floating_pnl_for_asset = unrealized_pnl - open_fee
                    floating_pnl_for_today = unrealized_pnl - open_fee

                    if key not in merged_map:
                        merged_map[key] = {
                            "symbol": symbol_code,
                            "direction": direction,
                            "volume": volume,
                            "entry_price_sum": (cost_price or 0.0) * volume,
                            "current_price": current_price,
                            "unrealized_pnl": net_unrealized_pnl,
                            "floating_pnl_for_asset": floating_pnl_for_asset,
                            "floating_pnl_for_today": floating_pnl_for_today,
                            "fee": open_fee,
                            "market": market,
                            "mode": mode,
                            "created_at": created_at,
                            "is_today": is_today_open,
                            "merged_ids": [pos_id],
                            "margin_sum": TradingRules.calculate_margin(symbol_code, volume, cost_price or 0.0)
                        }
                    else:
                        item = merged_map[key]
                        item["volume"] += volume
                        item["entry_price_sum"] += (cost_price or 0.0) * volume
                        item["unrealized_pnl"] += net_unrealized_pnl
                        item["floating_pnl_for_asset"] += floating_pnl_for_asset
                        item["floating_pnl_for_today"] += floating_pnl_for_today
                        item["fee"] += open_fee
                        item["merged_ids"].append(pos_id)
                        item["margin_sum"] += TradingRules.calculate_margin(symbol_code, volume, cost_price or 0.0)
                        if is_today_open:
                            item["is_today"] = True # 如果有多个持仓且其中一个是今天开的，整体标记为包含今日仓
                        if created_at and (not item["created_at"] or created_at < item["created_at"]):
                            item["created_at"] = created_at

        position_list = []
        total_floating_pnl_asset = 0.0
        total_floating_pnl_today = 0.0
        
        for key, item in merged_map.items():
            avg_entry_price = item["entry_price_sum"] / item["volume"] if item["volume"] > 0 else 0.0
            total_floating_pnl_asset += item["floating_pnl_for_asset"]
            total_floating_pnl_today += item["floating_pnl_for_today"]
            
            # 计算杠杆后的收益率 (盈亏 / 总保证金)
            pnl_percent = 0.0
            margin_sum = item.get("margin_sum", 0.0)
            if margin_sum > 0:
                pnl_percent = (item["unrealized_pnl"] / margin_sum) * 100
            
            created_at_str = item["created_at"].isoformat() if item["created_at"] else None
            
            position_list.append({
                "symbol": item["symbol"],
                "direction": item["direction"],
                "volume": item["volume"],
                "entry_price": float(avg_entry_price),
                "current_price": float(item["current_price"]) if item["current_price"] is not None else None,
                "unrealized_pnl": float(item["unrealized_pnl"]),
                "pnl_percent": float(pnl_percent),
                "fee": float(item["fee"]),
                "market": item["market"],
                "mode": item["mode"],
                "created_at": created_at_str,
                "is_today": item.get("is_today", False),
                "hold_time": _calculate_hold_time(created_at_str),
                "merged_ids": item["merged_ids"]
            })
        
        # 检查是否是交易时间
        is_trading_time = not TradingRules.is_market_closed()
        
        realtime_account_data = _normalize_account_data(account_data, is_trading_time) if isinstance(account_data, dict) else None
        if realtime_account_data is None:
            last_good = _last_good_account.get(user_id)
            if isinstance(last_good, dict):
                realtime_account_data = {**last_good, "is_trading_time": is_trading_time, "stale": True}
        else:
            _last_good_account[user_id] = {k: realtime_account_data[k] for k in realtime_account_data.keys()}
        
        logger.debug(f"WebSocket realtime account data: {realtime_account_data}")
        
        return realtime_account_data, position_list
        
    except Exception as e:
        logger.error(f"获取用户数据失败: {e}")
        last_good = _last_good_account.get(user_id)
        if isinstance(last_good, dict):
            return {**last_good, "stale": True}, []
        return None, []


async def periodic_data_update():
    """定期更新所有用户的数据"""
    logger.info("WebSocket 定期更新任务已启动")
    
    # 记录上一次的市场状态
    last_market_closed = None
    
    while True:
        try:
            # 检查市场状态
            market_closed = TradingRules.is_market_closed()
            
            # 根据市场状态选择更新间隔
            if market_closed:
                update_interval = DATA_UPDATE_INTERVAL_AFTER_MARKET
                if last_market_closed != market_closed:
                    logger.info("检测到市场已收盘，自动降低WebSocket更新频率")
            else:
                update_interval = DATA_UPDATE_INTERVAL
                if last_market_closed != market_closed:
                    logger.info("检测到市场已开盘，自动恢复WebSocket更新频率")
            
            # 更新上一次的市场状态
            last_market_closed = market_closed
            
            # 如果没有连接，停止推送
            if not connections:
                await asyncio.sleep(update_interval)
                continue
            
            # 获取所有连接的用户
            user_ids = list(connections.keys())
            
            # 并发获取所有用户的数据，使用Semaphore限制并发数
            async def update_user(user_id: int):
                try:
                    account_data, position_data = await get_user_data_from_cache(user_id)
                    seq = _next_seq(user_id)
                    server_ts = time.time()
                    messages = [
                        {"type": "position", "data": position_data, "seq": seq, "server_ts": server_ts}
                    ]
                    if isinstance(account_data, dict):
                        account_data = {**account_data, "seq": seq, "server_ts": server_ts}
                        messages.insert(0, {"type": "account", "data": account_data})
                    await broadcast_to_user(user_id, messages)
                except Exception as e:
                    logger.error(f"更新用户 {user_id} 数据失败: {e}")
            
            # 使用Semaphore限制并发数
            data_fetch_semaphore = asyncio.Semaphore(MAX_CONCURRENT_DATA_FETCH)
            
            async def limited_update_user(user_id: int):
                async with data_fetch_semaphore:
                    await update_user(user_id)
            
            # 并发更新所有用户
            start_time = time.time()
            await asyncio.gather(
                *[limited_update_user(uid) for uid in user_ids],
                return_exceptions=True
            )
            total_time = time.time() - start_time
            logger.info(f"更新所有用户数据完成，耗时: {total_time:.2f}秒, 用户数: {len(user_ids)}")
            
            # 记录系统资源监控
            if total_time > 1.0:  # 当更新时间超过1秒时记录资源使用情况
                load = get_system_load()
                logger.warning(f"更新时间较长: {total_time:.2f}秒, 系统负载: CPU={load['cpu_percent']:.1f}%, 内存={load['memory_percent']:.1f}%")
            
            # 记录消息处理时间
            websocket_monitor.record_message_time(total_time)
            
            # 等待下一次更新
            await asyncio.sleep(update_interval)
            
        except asyncio.CancelledError:
            logger.info("WebSocket 定期更新任务被取消")
            break
        except Exception as e:
            logger.error(f"定期更新数据失败: {e}")
            # 异常时使用当前的更新间隔
            market_closed = TradingRules.is_market_closed()
            update_interval = DATA_UPDATE_INTERVAL_AFTER_MARKET if market_closed else DATA_UPDATE_INTERVAL
            await asyncio.sleep(update_interval)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket 连接处理"""
    global _update_task
    
    logger.debug("新的 WebSocket 连接请求")
    
    # 启动定期更新任务（如果还没有启动）
    if _update_task is None or _update_task.done():
        _update_task = asyncio.create_task(periodic_data_update())
        logger.info("WebSocket 定期更新任务已启动")
    
    await websocket.accept()
    logger.debug("WebSocket 连接已接受")
    
    # 验证 Token
    token = websocket.query_params.get("token") or websocket.query_params.get("access_token")
    user_id = get_user_id_from_token(token) if token else None
    
    if user_id is None:
        logger.warning("WebSocket 连接验证失败")
        await websocket.close(code=4001)
        return
    
    # 检查连接数限制
    # 获取动态调整的连接数限制
    max_connections_per_user, max_total_connections = get_current_max_connections()
    
    # 检查每用户连接数限制
    if user_id in connections and len(connections[user_id]) >= max_connections_per_user:
        logger.warning(f"用户 {user_id} 连接数超过限制 (当前: {len(connections[user_id])}, 限制: {max_connections_per_user})")
        await websocket.close(code=4002, reason="Too many connections")
        return
    
    # 检查总连接数限制
    total_connections = sum(len(conns) for conns in connections.values())
    if total_connections >= max_total_connections:
        logger.warning(f"总连接数超过限制 (当前: {total_connections}, 限制: {max_total_connections})")
        await websocket.close(code=4002, reason="Server busy")
        return
    
    # 添加到连接列表
    if user_id not in connections:
        connections[user_id] = set()
        logger.info(f"用户 {user_id} 首次连接")
    
    connections[user_id].add(websocket)
    # 记录连接到监控系统
    websocket_monitor.add_connection(user_id)
    logger.info(f"用户 {user_id} 连接已添加，当前连接数: {len(connections[user_id])}")
    
    # 发送初始数据
    try:
        account_data, position_data = await get_user_data_from_cache(user_id)
        seq = _next_seq(user_id)
        server_ts = time.time()
        if isinstance(account_data, dict):
            await websocket.send_json({"type": "account", "data": {**account_data, "seq": seq, "server_ts": server_ts}})
        await websocket.send_json({"type": "position", "data": position_data, "seq": seq, "server_ts": server_ts})
    except Exception as e:
        logger.error(f"发送初始数据失败: {e}")
    
    # 保持连接
    try:
        while True:
            # 设置接收超时，支持心跳检测
            try:
                message = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                
                # 处理心跳
                try:
                    data = json.loads(message)
                    if data.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                except json.JSONDecodeError:
                    pass
            except asyncio.TimeoutError:
                # 发送心跳检测
                try:
                    await websocket.send_json({"type": "ping"})
                    # 等待pong响应
                    response = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
                    try:
                        data = json.loads(response)
                        if data.get("type") != "pong":
                            logger.warning(f"用户 {user_id} 心跳响应异常")
                    except json.JSONDecodeError:
                        logger.warning(f"用户 {user_id} 心跳响应格式错误")
                except asyncio.TimeoutError:
                    logger.warning(f"用户 {user_id} 心跳超时，断开连接")
                    break
            except Exception as e:
                logger.debug(f"用户 {user_id} 连接异常: {e}")
                break
    except WebSocketDisconnect:
        logger.debug(f"用户 {user_id} 断开连接")
    finally:
        # 清理连接
        if user_id in connections:
            connections[user_id].discard(websocket)
            # 记录连接断开到监控系统
            websocket_monitor.remove_connection(user_id)
            if not connections[user_id]:
                del connections[user_id]
                logger.info(f"用户 {user_id} 的所有连接已断开")
