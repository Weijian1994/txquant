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
    print(f"尝试发送数据到用户 {user_id}")
    if user_id not in connections:
        print(f"用户 {user_id} 不在连接列表中")
        return
    
    # 延迟导入价格服务
    price_service = None
    try:
        from app.main import price_service
    except ImportError:
        pass
    
    try:
        # 获取数据库连接
        db = next(get_db())
        
        # 使用价格服务更新持仓价格
        if price_service:
            print(f"使用价格服务更新用户 {user_id} 的持仓价格")
            price_service.update_position_prices(db)
        
        # 提交事务，确保数据已保存
        db.commit()
        
        # 获取账户信息
        account = db.query(Account).filter(Account.user_id == user_id).first()
        account_data = {
            "total_asset": account.total_asset if account else 100000,
            "today_pnl": account.today_pnl if account else 0
        }
        
        # 获取持仓信息，只查询需要的字段
        positions = db.query(Position.id, Position.user_id, Position.symbol, Position.direction, Position.volume, Position.entry_price, Position.current_price, Position.unrealized_pnl, Position.market, Position.mode).filter(Position.user_id == user_id).all()
        print(f"获取到用户 {user_id} 的 {len(positions)} 个持仓")
        position_data = []
        for p in positions:
            # 直接从价格服务获取最新价格
            symbol = p.symbol.split('.')[1] if '.' in p.symbol else p.symbol
            current_price = price_service.get_price(symbol) if price_service else p.current_price
            # 计算最新的浮动盈亏
            unrealized_pnl = p.unrealized_pnl
            if p.entry_price and current_price:
                if symbol.startswith('rb'):
                    unrealized_pnl = (current_price - p.entry_price) * p.volume * 10
                elif len(symbol) == 6 and symbol.isdigit():
                    unrealized_pnl = (current_price - p.entry_price) * p.volume
            
            # 计算手续费
            fee = 0.0
            if p.entry_price and p.volume:
                # 股票手续费：万分之3，最低5元
                if len(symbol) == 6 and symbol.isdigit():
                    amount = p.entry_price * p.volume
                    fee = max(amount * 0.0003, 5.0)
                # 期货手续费：螺纹钢3元/手，其他品种5元/手
                elif symbol.startswith('rb'):
                    fee = 3.0 * p.volume
                else:
                    fee = 5.0 * p.volume
            
            position_data.append({
                "symbol": symbol,  # 移除交易所前缀
                "direction": p.direction.value if p.direction else "long",
                "volume": p.volume,
                "entry_price": p.entry_price,
                "current_price": current_price,
                "unrealized_pnl": unrealized_pnl,
                "fee": fee,  # 手续费
                "market": p.market.value if p.market else "future",
                "mode": p.mode if hasattr(p, 'mode') else "sim",  # 使用数据库中存储的模式
                "hold_time": "1天"  # 临时硬编码，后续可根据实际持仓时间计算
            })
        
        # 打印推送的数据
        print(f"推送的持仓数据: {position_data}")
        
        # 批量发送数据
        messages = [
            {"type": "account", "data": account_data},
            {"type": "position", "data": position_data}
        ]
        
        # 发送数据到所有连接
        print(f"向用户 {user_id} 的 {len(connections[user_id])} 个连接发送数据")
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
            print(f"用户 {user_id} 的连接列表为空，已删除")
            
    except Exception as e:
        print(f"获取用户数据失败: {e}")


async def periodic_data_update():
    """定期更新所有用户的数据"""
    print("定期更新任务已启动")
    while True:
        try:
            # 遍历所有连接的用户
            print(f"当前连接的用户数: {len(connections)}")
            for user_id in list(connections.keys()):
                print(f"处理用户: {user_id}")
                await send_user_data(user_id)
            # 等待指定的时间间隔
            print(f"等待 {DATA_UPDATE_INTERVAL} 秒后再次更新")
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
    
    print("新的WebSocket连接请求")
    # 启动定期更新任务（如果还没有启动）
    if update_task is None or update_task.done():
        update_task = asyncio.create_task(periodic_data_update())
        print("定期更新任务已启动")
    
    await websocket.accept()
    print("WebSocket连接已接受")
    token = websocket.query_params.get("token") or websocket.query_params.get("access_token")
    print(f"获取到token: {token}")
    user_id = get_user_id_from_token(token) if token else None
    print(f"解析到的用户ID: {user_id}")
    if user_id is None:
        print("用户ID为空，关闭连接")
        await websocket.close(code=4001)
        return
    
    # 检查连接数限制
    if user_id in connections and len(connections[user_id]) >= MAX_CONNECTIONS_PER_USER:
        print(f"用户 {user_id} 连接数超过限制")
        await websocket.close(code=4002, reason="Too many connections")
        return
    
    # 添加到连接列表
    if user_id not in connections:
        connections[user_id] = []
        print(f"用户 {user_id} 首次连接")
    connections[user_id].append(websocket)
    print(f"用户 {user_id} 连接已添加，当前连接数: {len(connections[user_id])}")
    
    # 发送初始数据
    print(f"向用户 {user_id} 发送初始数据")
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
