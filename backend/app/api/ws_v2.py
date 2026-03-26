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
    """判断当前是否处于收盘时间
    
    返回 True 表示市场已收盘，False 表示市场未收盘
    """
    from datetime import datetime, time
    
    # 获取当前时间
    now = datetime.now()
    current_time = now.time()
    
    # 定义交易时间范围（这里使用默认的期货交易时间，实际应根据具体市场调整）
    # 日盘：9:00-11:30, 13:30-15:00
    # 夜盘：21:00-次日2:30
    day_start1 = time(9, 0, 0)
    day_end1 = time(11, 30, 0)
    day_start2 = time(13, 30, 0)
    day_end2 = time(15, 0, 0)
    night_start = time(21, 0, 0)
    night_end = time(2, 30, 0)
    
    # 检查是否在交易时间内
    # 日盘时间判断
    if (day_start1 <= current_time <= day_end1) or (day_start2 <= current_time <= day_end2):
        return False
    
    # 夜盘时间判断（跨越午夜）
    # 夜盘时间：21:00-24:00 或 00:00-02:30
    if night_start <= current_time or current_time <= night_end:
        return False
    
    # 其他时间都是收盘时间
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
        connections[user_id].discard(ws)
    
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
    """从缓存获取用户数据"""
    try:
        # 从 Redis 获取账户基础数据 (静态权益、已实现盈亏)
        account_base = cache.get(f"account:{user_id}") or {
            "total_asset": 100000.0,
            "static_balance": 100000.0,
            "today_pnl": 0.0,
            "realized_pnl": 0.0
        }
        
        static_balance = account_base.get("static_balance", 100000.0)
        realized_pnl = account_base.get("realized_pnl", 0.0)
        
        # 从 Redis 获取持仓数据
        positions_data = cache.hgetall(f"positions:{user_id}")
        
        # 合并同品种持仓逻辑
        merged_map = {}
        from app.services.trading_rules import TradingRules
        from datetime import datetime
        now = datetime.now()
        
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
                
                # 从 Redis 获取最新价格 (优先尝试带前缀的完整符号，再尝试代码)
                price_data = cache.get(f"price:{symbol}") or cache.get(f"price:{symbol_code}")
                current_price = price_data.get("price") if price_data else pos_data.get("current_price")
                
                # 获取品种基本规则
                rules = TradingRules.get_rules(symbol_code)
                multiplier = rules.get('multiplier', 10)
                
                # 计算开仓手续费 (基于名义价值)
                open_fee = TradingRules.calculate_fee(symbol_code, volume, entry_price)
                
                # 计算平仓手续费 (预估，基于当前价格)
                close_fee = TradingRules.calculate_fee(symbol_code, volume, current_price or entry_price, is_open=False)
                
                # 计算最新盈亏
                unrealized_pnl = 0.0
                if current_price and entry_price:
                    if direction == "long" or direction == 1:
                        unrealized_pnl = (current_price - entry_price) * volume * multiplier
                    else:
                        unrealized_pnl = (entry_price - current_price) * volume * multiplier
                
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

                total_fees = open_fee + close_fee if is_today_open else close_fee
                net_unrealized_pnl = unrealized_pnl - total_fees
                
                if key not in merged_map:
                    merged_map[key] = {
                        "symbol": symbol_code,
                        "direction": direction,
                        "volume": volume,
                        "entry_price_sum": entry_price * volume,
                        "current_price": current_price,
                        "unrealized_pnl": net_unrealized_pnl,
                        "fee": open_fee,
                        "market": pos_data.get("market", "future"),
                        "mode": mode,
                        "created_at": created_at,
                        "merged_ids": [pos_id],
                        "margin_sum": TradingRules.calculate_margin(symbol_code, volume, entry_price)
                    }
                else:
                    item = merged_map[key]
                    item["volume"] += volume
                    item["entry_price_sum"] += entry_price * volume
                    item["unrealized_pnl"] += net_unrealized_pnl
                    item["fee"] += open_fee
                    item["merged_ids"].append(pos_id)
                    item["margin_sum"] += TradingRules.calculate_margin(symbol_code, volume, entry_price)
                    if created_at and (not item["created_at"] or created_at < item["created_at"]):
                        item["created_at"] = created_at

        position_list = []
        total_floating_pnl = 0.0
        
        for key, item in merged_map.items():
            avg_entry_price = item["entry_price_sum"] / item["volume"] if item["volume"] > 0 else 0.0
            total_floating_pnl += item["unrealized_pnl"]
            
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
                "hold_time": _calculate_hold_time(created_at_str),
                "merged_ids": item["merged_ids"]
            })
        
        # 实时计算总资产和今日盈亏
        # 统一使用 float() 转换，避免 JSON 序列化 Decimal 错误
        realtime_account_data = {
            "total_asset": float(static_balance + total_floating_pnl),
            "today_pnl": float(realized_pnl + total_floating_pnl),
            "static_balance": float(static_balance),
            "realized_pnl": float(realized_pnl),
            "floating_pnl": float(total_floating_pnl)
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
