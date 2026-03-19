import json
import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.core.security import decode_access_token
from app.db import SessionLocal
from app.models.position import Position
from app.models.account import Account

router = APIRouter(tags=["websocket"])

# In-memory connection manager; per-user list of websockets
connections: dict[int, list[WebSocket]] = {}
# 每个用户的最大连接数
MAX_CONNECTIONS_PER_USER = 5
# 数据更新间隔（秒）
DATA_UPDATE_INTERVAL = 5


def get_user_id_from_token(token: str) -> int | None:
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        return None
    try:
        return int(payload["sub"])
    except (ValueError, TypeError):
        return None


def get_db():
    """获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


async def send_user_data(user_id: int):
    """发送用户数据到所有连接"""
    if user_id not in connections:
        return
    
    try:
        # 获取数据库连接
        db = next(get_db())
        
        # 获取账户信息
        account = db.query(Account).filter(Account.user_id == user_id).first()
        account_data = {
            "total_asset": account.total_asset if account else 100000,
            "today_pnl": account.today_pnl if account else 0
        }
        
        # 获取持仓信息
        positions = db.query(Position).filter(Position.user_id == user_id).all()
        position_data = [
            {
                "symbol": p.symbol.split('.')[1] if '.' in p.symbol else p.symbol,  # 移除交易所前缀
                "direction": p.direction.value if p.direction else "long",
                "volume": p.volume,
                "unrealized_pnl": p.unrealized_pnl,
                "market": p.market.value if p.market else "future",
                "mode": "sim"  # 默认模拟盘
            }
            for p in positions
        ]
        
        # 批量发送数据
        messages = [
            {"type": "account", "data": account_data},
            {"type": "position", "data": position_data}
        ]
        
        # 发送数据到所有连接
        for ws in connections[user_id]:
            try:
                for message in messages:
                    await ws.send_json(message)
                print(f"成功发送数据到用户 {user_id}")
            except Exception as e:
                print(f"发送数据失败: {e}")
                # 移除无效连接
                if ws in connections[user_id]:
                    connections[user_id].remove(ws)
        
        # 清理空连接列表
        if not connections[user_id]:
            del connections[user_id]
            
    except Exception as e:
        print(f"获取用户数据失败: {e}")


async def periodic_data_update():
    """定期更新所有用户的数据"""
    while True:
        try:
            # 遍历所有连接的用户
            for user_id in list(connections.keys()):
                await send_user_data(user_id)
            # 等待指定的时间间隔
            await asyncio.sleep(DATA_UPDATE_INTERVAL)
        except Exception as e:
            print(f"定期更新数据失败: {e}")
            # 继续执行，不中断循环
            await asyncio.sleep(DATA_UPDATE_INTERVAL)

# 启动定期更新任务
update_task = None

@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    global update_task
    
    # 启动定期更新任务（如果还没有启动）
    if update_task is None or update_task.done():
        update_task = asyncio.create_task(periodic_data_update())
    
    await websocket.accept()
    token = websocket.query_params.get("token") or websocket.query_params.get("access_token")
    user_id = get_user_id_from_token(token) if token else None
    if user_id is None:
        await websocket.close(code=4001)
        return
    
    # 检查连接数限制
    if user_id in connections and len(connections[user_id]) >= MAX_CONNECTIONS_PER_USER:
        await websocket.close(code=4002, reason="Too many connections")
        return
    
    # 添加到连接列表
    if user_id not in connections:
        connections[user_id] = []
    connections[user_id].append(websocket)
    
    # 发送初始数据
    await send_user_data(user_id)
    
    try:
        # 设置心跳超时
        last_ping = asyncio.get_event_loop().time()
        ping_timeout = 60  # 60秒
        
        while True:
            # 接收消息，设置超时
            try:
                message = await asyncio.wait_for(websocket.receive_text(), timeout=ping_timeout)
                
                # 处理心跳
                try:
                    data = json.loads(message)
                    if data.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                        last_ping = asyncio.get_event_loop().time()
                except json.JSONDecodeError:
                    pass
                    
            except asyncio.TimeoutError:
                # 心跳超时
                print(f"WebSocket 心跳超时: {user_id}")
                break
                
    except WebSocketDisconnect:
        pass
    finally:
        # 清理连接
        if user_id in connections:
            conns = connections[user_id]
            if websocket in conns:
                conns.remove(websocket)
            if not conns:
                del connections[user_id]
