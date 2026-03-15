import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from app.core.security import decode_access_token

router = APIRouter(tags=["websocket"])

# In-memory connection manager; per-user list of websockets
connections: dict[int, list[WebSocket]] = {}


def get_user_id_from_token(token: str) -> int | None:
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        return None
    try:
        return int(payload["sub"])
    except (ValueError, TypeError):
        return None


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    token = websocket.query_params.get("token") or websocket.query_params.get("access_token")
    user_id = get_user_id_from_token(token) if token else None
    if user_id is None:
        await websocket.close(code=4001)
        return
    if user_id not in connections:
        connections[user_id] = []
    connections[user_id].append(websocket)
    try:
        # Send initial account snapshot (mock)
        await websocket.send_json({"type": "account", "data": {"total_asset": 152300, "today_pnl": 1200}})
        await websocket.send_json({"type": "position", "data": []})
        while True:
            _ = await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        if user_id in connections:
            conns = connections[user_id]
            if websocket in conns:
                conns.remove(websocket)
            if not conns:
                del connections[user_id]
