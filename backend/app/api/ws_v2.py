"""
WebSocket V2：从 Redis 读取数据，支持并发广播

核心优化：
1. 从 Redis 读取行情数据，不再查数据库
2. 并发广播，提升多连接时的性能
3. 无连接时停止数据推送，减少资源占用
"""
import json
import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Dict, List, Set, Optional
import logging

from app.core.security import decode_access_token
from app.core.cache import cache
from app.core.websocket_monitor import websocket_monitor

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])

# 连接管理
connections: Dict[int, Set[WebSocket]] = {}
MAX_CONNECTIONS_PER_USER = 5  # 默认每用户最大连接数
MAX_TOTAL_CONNECTIONS = 100  # 默认总最大连接数
DATA_UPDATE_INTERVAL = 0.5  # 优化频率：0.5秒更新一次（提升实时感）
DATA_UPDATE_INTERVAL_AFTER_MARKET = 30  # 收盘后更新频率：30秒更新一次

# 系统负载阈值
CPU_LOAD_THRESHOLD = 80.0  # CPU负载阈值（百分比）
MEMORY_LOAD_THRESHOLD = 85.0  # 内存负载阈值（百分比）

# 动态连接数调整
MIN_CONNECTIONS_PER_USER = 2  # 每用户最小连接数
MIN_TOTAL_CONNECTIONS = 50  # 总最小连接数

# 全局更新任务
_update_task: Optional[asyncio.Task] = None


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
    """判断当前是否处于收盘时间（针对中国A股和期货市场优化）
    
    规则：
    1. 周六、周日全天收盘（除非有夜盘延续到周六凌晨）
    2. A股交易时间：9:30-11:30, 13:00-15:00
    3. 期货交易时间：9:00-10:15, 10:30-11:30, 13:30-15:00
    4. 期货夜盘：21:00-次日02:30 (不同品种结束时间不同，统一取最晚)
    5. 节假日暂不处理（需外部API或维护列表）
    """
    from datetime import datetime, time, timedelta
    
    # 获取当前时间
    now = datetime.now()
    weekday = now.weekday()  # 0-6, 0是周一, 5是周六, 6是周日
    current_time = now.time()
    
    # 1. 检查周六凌晨 (周五夜盘延续)
    # 假设夜盘最晚到 02:30
    if weekday == 5:  # 周六
        if current_time <= time(2, 30, 0):
            return False  # 周五夜盘还没结束
        return True  # 周六白天
        
    # 2. 检查周日
    if weekday == 6:  # 周日
        # 周日晚上 21:00 之后有些品种可能有模拟盘或准备阶段，但正式交易通常周一才开始
        # 统一视为收盘
        return True
        
    # 3. 检查周一至周五
    # 夜盘 (21:00 - 23:59:59)
    if current_time >= time(21, 0, 0):
        # 周五晚上有夜盘，周一到周四晚上也有夜盘
        return False
        
    # 凌晨 (00:00 - 02:30)
    if current_time <= time(2, 30, 0):
        # 周一凌晨通常没有夜盘（除非上周五延续，但在weekday=0已经覆盖）
        # 周二到周六凌晨有夜盘（weekday 1-5）
        if weekday == 0: # 周一凌晨
            return True
        return False
        
    # 日盘 - 包含 A 股和期货的最广范围
    # 09:00 - 15:00 之间基本都有交易，除了中午休市
    # 早盘: 09:00 - 11:30
    if time(9, 0, 0) <= current_time <= time(11, 30, 5): # 稍微多给5秒冗余
        return False
        
    # 午间休市: 11:30 - 13:00 (A股13:00开始, 期货13:30开始)
    if time(11, 30, 5) < current_time < time(13, 0, 0):
        return True
        
    # 下午盘: 13:00 - 15:00 (A股15:00结束, 期货15:00结束)
    if time(13, 0, 0) <= current_time <= time(15, 0, 5):
        return False
        
    # 其他时间 (15:00 - 21:00) 均为收盘
    return True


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
    
    # 并发发送
    async def send_to_connection(ws: WebSocket):
        try:
            for message in messages:
                await ws.send_json(message)
        except Exception as e:
            logger.debug(f"发送消息失败: {e}")
            # 标记为待移除
            return ws
        return None
    
    # 并发执行所有发送
    results = await asyncio.gather(
        *[send_to_connection(ws) for ws in user_connections],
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
    try:
        # 从 Redis 获取账户基础数据 (静态权益、已实现盈亏)
        account_base = cache.get(f"account:{user_id}")
        
        if not account_base:
            # 如果缓存过期，从数据库获取最新的基础数据
            from app.db import SessionLocal
            from app.models.account import Account
            db = SessionLocal()
            try:
                row = db.query(Account).filter(Account.user_id == user_id).first()
                if row:
                    account_base = {
                        "static_balance": float(row.static_balance or 100000.0),
                        "realized_pnl": float(row.realized_pnl or 0.0)
                    }
                    # 重新存入缓存，5秒过期
                    cache.set(f"account:{user_id}", account_base, expire=5)
                else:
                    account_base = {
                        "static_balance": 100000.0,
                        "realized_pnl": 0.0
                    }
            finally:
                db.close()
        
        static_balance = account_base.get("static_balance", 100000.0)
        realized_pnl = account_base.get("realized_pnl", 0.0)
        
        # 从 Redis 获取持仓数据
        positions_data = cache.hgetall(f"positions:{user_id}")
        
        # 合并同品种持仓逻辑
        merged_map = {}
        from app.services.trading_rules import TradingRules
        from datetime import datetime
        now = datetime.now()
        
        # 批量获取价格数据以优化性能
        symbols_to_fetch = set()
        for pos_data in positions_data.values():
            if isinstance(pos_data, dict):
                symbol = pos_data.get("symbol", "")
                if symbol:
                    symbols_to_fetch.add(symbol)
                    # 添加可能的变体 Key
                    if '.' in symbol:
                        symbols_to_fetch.add(symbol.split('.')[1])
                        symbols_to_fetch.add(symbol.split('.')[-1])
                    else:
                        symbols_to_fetch.add(symbol)
        
        # 批量获取价格
        price_map = {}
        for s in symbols_to_fetch:
            p_data = cache.get(f"price:{s}")
            if p_data:
                price_map[s] = p_data
        
        for pos_id, pos_data in positions_data.items():
            if isinstance(pos_data, dict):
                symbol = pos_data.get("symbol", "")
                entry_price = pos_data.get("entry_price", 0)
                volume = pos_data.get("volume", 0)
                direction_raw = pos_data.get("direction", "long")
                direction = "long" if direction_raw in ["long", 1, "1"] else "short"
                mode = pos_data.get("mode", "sim")
                created_at_str = pos_data.get("created_at")
                
                # 唯一键：品种 + 方向 + 模式
                # 处理 symbol 格式 (SHFE.rb2605 -> rb2605)
                symbol_code = symbol.split('.')[1] if '.' in symbol else symbol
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
                
                current_price = price_data.get("price") if (price_data and isinstance(price_data, dict)) else pos_data.get("current_price")
                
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
                open_fee = TradingRules.calculate_fee(symbol_code, volume, entry_price, is_open=True)
                
                # 计算平仓手续费 (预估，基于当前价格，考虑平今)
                close_fee = TradingRules.calculate_fee(symbol_code, volume, current_price or entry_price, is_open=False, is_today=is_today_open)
                
                # 计算最新盈亏
                unrealized_pnl = 0.0
                if current_price and entry_price:
                    if direction == "long" or direction == 1:
                        unrealized_pnl = (current_price - entry_price) * volume * multiplier
                    else:
                        unrealized_pnl = (entry_price - current_price) * volume * multiplier

                total_fees = open_fee + close_fee if is_today_open else close_fee
                # net_unrealized_pnl 依然扣除所有费用，用于持仓列表显示真实价值
                net_unrealized_pnl = unrealized_pnl - total_fees
                
                # 但账户层面的 total_floating_pnl 计算需要区分 asset 和 today_pnl
                # 避免 total_asset 重复扣除开仓手续费（因为 static_balance 已扣）
                floating_pnl_for_asset = unrealized_pnl - close_fee
                floating_pnl_for_today = unrealized_pnl - total_fees

                if key not in merged_map:
                    merged_map[key] = {
                        "symbol": symbol_code,
                        "direction": direction,
                        "volume": volume,
                        "entry_price_sum": entry_price * volume,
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
                        "margin_sum": TradingRules.calculate_margin(symbol_code, volume, entry_price)
                    }
                else:
                    item = merged_map[key]
                    item["volume"] += volume
                    item["entry_price_sum"] += entry_price * volume
                    item["unrealized_pnl"] += net_unrealized_pnl
                    item["floating_pnl_for_asset"] += floating_pnl_for_asset
                    item["floating_pnl_for_today"] += floating_pnl_for_today
                    item["fee"] += open_fee
                    item["merged_ids"].append(pos_id)
                    item["margin_sum"] += TradingRules.calculate_margin(symbol_code, volume, entry_price)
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
        
        # 实时计算总资产和今日盈亏
        # 统一使用 float() 转换，避免 JSON 序列化 Decimal 错误
        realtime_account_data = {
            "total_asset": float(static_balance + total_floating_pnl_asset),
            "today_pnl": float(realized_pnl + total_floating_pnl_today),
            "static_balance": float(static_balance),
            "realized_pnl": float(realized_pnl),
            "floating_pnl": float(total_floating_pnl_today)
        }
        
        return realtime_account_data, position_list
        
    except Exception as e:
        logger.error(f"获取用户数据失败: {e}")
        return {"total_asset": 100000, "today_pnl": 0}, []


async def periodic_data_update():
    """定期更新所有用户的数据"""
    logger.info("WebSocket 定期更新任务已启动")
    
    # 记录上一次的市场状态
    last_market_closed = None
    
    while True:
        try:
            # 检查市场状态
            market_closed = is_market_closed()
            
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
                logger.debug("没有活跃连接，暂停推送")
                await asyncio.sleep(update_interval)
                continue
            
            # 获取所有连接的用户
            user_ids = list(connections.keys())
            
            # 记录消息处理开始时间
            update_start_time = asyncio.get_event_loop().time()
            
            # 并发获取所有用户的数据
            async def update_user(user_id: int):
                # 获取 TQSDK 状态
                tqsdk_status = cache.get("service:status:tqsdk") or "disconnected"
                
                # 收盘后只发送必要的数据，减少推送量
                account_data, position_data = await get_user_data_from_cache(user_id)
                messages = [
                    {"type": "account", "data": account_data},
                    {"type": "position", "data": position_data},
                    {"type": "status", "data": {"tqsdk": tqsdk_status, "market_closed": market_closed}}
                ]
                await broadcast_to_user(user_id, messages)
            
            # 并发更新所有用户
            await asyncio.gather(
                *[update_user(uid) for uid in user_ids],
                return_exceptions=True
            )
            
            # 记录消息处理时间
            update_end_time = asyncio.get_event_loop().time()
            processing_time = update_end_time - update_start_time
            websocket_monitor.record_message_time(processing_time)
            
            # 等待下一次更新
            await asyncio.sleep(update_interval)
            
        except asyncio.CancelledError:
            logger.info("WebSocket 定期更新任务被取消")
            break
        except Exception as e:
            logger.error(f"定期更新数据失败: {e}")
            # 异常时使用当前的更新间隔
            market_closed = is_market_closed()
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
        await websocket.send_json({"type": "account", "data": account_data})
        await websocket.send_json({"type": "position", "data": position_data})
    except Exception as e:
        logger.error(f"发送初始数据失败: {e}")
    
    # 保持连接
    try:
        while True:
            # 接收消息，设置超时
            try:
                message = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=60
                )
                
                # 处理心跳
                try:
                    data = json.loads(message)
                    if data.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                except json.JSONDecodeError:
                    pass
                    
            except asyncio.TimeoutError:
                # 心跳超时
                logger.debug(f"WebSocket 心跳超时: {user_id}")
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
