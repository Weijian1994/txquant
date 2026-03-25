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

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])

# 连接管理
connections: Dict[int, Set[WebSocket]] = {}
MAX_CONNECTIONS_PER_USER = 5
DATA_UPDATE_INTERVAL = 0.5  # 优化频率：0.5秒更新一次（提升实时感）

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
        
        position_list = []
        total_floating_pnl = 0.0
        
        from datetime import datetime
        now = datetime.now()
        
        for pos_id, pos_data in positions_data.items():
            if isinstance(pos_data, dict):
                symbol = pos_data.get("symbol", "")
                entry_price = pos_data.get("entry_price", 0)
                volume = pos_data.get("volume", 0)
                created_at_str = pos_data.get("created_at")
                
                # 从 Redis 获取最新价格
                price_data = cache.get(f"price:{symbol}")
                current_price = price_data.get("price") if price_data else pos_data.get("current_price")
                
                # 获取实时手续费 (统一逻辑)
                from app.services.trading_rules import TradingRules
                
                # 获取品种基本规则
                rules = TradingRules.get_rules(symbol)
                multiplier = rules.get('multiplier', 10)
                
                # 计算开仓手续费 (基于名义价值)
                open_fee = TradingRules.calculate_fee(symbol, volume, entry_price)
                
                # 计算平仓手续费 (预估，基于当前价格)
                close_fee = TradingRules.calculate_fee(symbol, volume, current_price or entry_price, is_open=False)
                
                # 计算最新盈亏
                unrealized_pnl = 0.0
                
                if current_price and entry_price:
                    direction = pos_data.get("direction", "long")
                    if direction == "long" or direction == 1:
                        unrealized_pnl = (current_price - entry_price) * volume * multiplier
                    else:
                        unrealized_pnl = (entry_price - current_price) * volume * multiplier
                
                # 判断是否为今日开仓 (用于资产统计逻辑)
                is_today_open = False
                if created_at_str:
                    try:
                        created_at = datetime.fromisoformat(created_at_str.replace('Z', '+00:00'))
                        if created_at.date() == now.date():
                            is_today_open = True
                    except Exception:
                        pass
                
                # 只有今日开仓的部分，盈亏和资产才需要扣除开平双边手续费
                # 过夜持仓的开仓费已在开仓当日扣除，今日只需关注浮动盈亏和平仓费预扣
                total_fees = open_fee + close_fee if is_today_open else close_fee
                
                net_unrealized_pnl = unrealized_pnl - total_fees
                total_floating_pnl += net_unrealized_pnl
                
                position_list.append({
                    "symbol": symbol,
                    "direction": pos_data.get("direction", "long"),
                    "volume": volume,
                    "entry_price": entry_price,
                    "current_price": current_price,
                    "unrealized_pnl": net_unrealized_pnl,
                    "fee": open_fee, # 显示开仓手续费
                    "market": pos_data.get("market", "future"),
                    "mode": pos_data.get("mode", "sim"),
                    "created_at": created_at_str,
                    "hold_time": _calculate_hold_time(created_at_str)
                })
        
        # 实时计算总资产和今日盈亏
        # 今日盈亏 = 今日已实现盈亏 + 今日持仓的(浮动盈亏 - 开平手续费) + 过夜持仓的(今日浮动变动 - 平仓手续费)
        realtime_account_data = {
            "total_asset": static_balance + total_floating_pnl,
            "today_pnl": realized_pnl + total_floating_pnl,
            "static_balance": static_balance,
            "realized_pnl": realized_pnl,
            "floating_pnl": total_floating_pnl
        }
        
        return realtime_account_data, position_list
        
    except Exception as e:
        logger.error(f"获取用户数据失败: {e}")
        return {"total_asset": 100000, "today_pnl": 0}, []


async def periodic_data_update():
    """定期更新所有用户的数据"""
    logger.info("WebSocket 定期更新任务已启动")
    
    while True:
        try:
            # 如果没有连接，停止推送
            if not connections:
                logger.debug("没有活跃连接，暂停推送")
                await asyncio.sleep(DATA_UPDATE_INTERVAL)
                continue
            
            # 获取所有连接的用户
            user_ids = list(connections.keys())
            
            # 并发获取所有用户的数据
            async def update_user(user_id: int):
                # 获取 TQSDK 状态
                tqsdk_status = cache.get("service:status:tqsdk") or "disconnected"
                
                account_data, position_data = await get_user_data_from_cache(user_id)
                messages = [
                    {"type": "account", "data": account_data},
                    {"type": "position", "data": position_data},
                    {"type": "status", "data": {"tqsdk": tqsdk_status}}
                ]
                await broadcast_to_user(user_id, messages)
            
            # 并发更新所有用户
            await asyncio.gather(
                *[update_user(uid) for uid in user_ids],
                return_exceptions=True
            )
            
            # 等待下一次更新
            await asyncio.sleep(DATA_UPDATE_INTERVAL)
            
        except asyncio.CancelledError:
            logger.info("WebSocket 定期更新任务被取消")
            break
        except Exception as e:
            logger.error(f"定期更新数据失败: {e}")
            await asyncio.sleep(DATA_UPDATE_INTERVAL)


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
    if user_id in connections and len(connections[user_id]) >= MAX_CONNECTIONS_PER_USER:
        logger.warning(f"用户 {user_id} 连接数超过限制")
        await websocket.close(code=4002, reason="Too many connections")
        return
    
    # 添加到连接列表
    if user_id not in connections:
        connections[user_id] = set()
        logger.info(f"用户 {user_id} 首次连接")
    
    connections[user_id].add(websocket)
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
            if not connections[user_id]:
                del connections[user_id]
                logger.info(f"用户 {user_id} 的所有连接已断开")
