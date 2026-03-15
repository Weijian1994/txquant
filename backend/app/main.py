import os
import sys
from contextlib import asynccontextmanager

# 添加executor目录到Python搜索路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.db import engine, Base, SessionLocal
# 调试API导入
print("开始导入API模块...")
try:
    from app.api import auth
    print("✅ 导入auth模块成功")
except Exception as e:
    print(f"❌ 导入auth模块失败: {e}")

try:
    from app.api import strategies
    print("✅ 导入strategies模块成功")
except Exception as e:
    print(f"❌ 导入strategies模块失败: {e}")

try:
    from app.api import account
    print("✅ 导入account模块成功")
except Exception as e:
    print(f"❌ 导入account模块失败: {e}")

try:
    from app.api import compliance
    print("✅ 导入compliance模块成功")
except Exception as e:
    print(f"❌ 导入compliance模块失败: {e}")

try:
    from app.api import backtest
    print("✅ 导入backtest模块成功")
except Exception as e:
    print(f"❌ 导入backtest模块失败: {e}")

try:
    from app.api import user
    print("✅ 导入user模块成功")
except Exception as e:
    print(f"❌ 导入user模块失败: {e}")

try:
    from app.api import positions
    print("✅ 导入positions模块成功")
except Exception as e:
    print(f"❌ 导入positions模块失败: {e}")

try:
    from app.api import orders
    print("✅ 导入orders模块成功")
except Exception as e:
    print(f"❌ 导入orders模块失败: {e}")

try:
    from app.api import ws
    print("✅ 导入ws模块成功")
except Exception as e:
    print(f"❌ 导入ws模块失败: {e}")

from app.api import auth, strategies, account, compliance, backtest, user, positions, orders, ws
from app.config import settings
from app.core.security import get_password_hash
from app.models.user import User
from app.models.strategy import Strategy
from app.models.account import FutureAccount
from app.models.compliance import ComplianceFuture
from app.models.backtest import BacktestTask
from app.models.order import Order
from app.models.operation_log import OperationLog
from app.models.position import Position


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).first() is None:
            username = (settings.initial_username or "alex").strip()
            password = (settings.initial_password or "123456").strip()
            if username and password:
                db.add(User(username=username, password_hash=get_password_hash(password)))
                db.commit()
    finally:
        db.close()
    # 方便确认 .env 是否生效（登录限流开/关）
    limit = "enabled" if getattr(settings, "login_rate_limit_enabled", False) else "disabled"
    print(f"Login rate limit: {limit}", file=sys.stderr, flush=True)
    yield
    # shutdown if any


app = FastAPI(title="天行量化", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(strategies.router, prefix="/api")
app.include_router(account.router, prefix="/api")
app.include_router(compliance.router, prefix="/api")
app.include_router(backtest.router, prefix="/api")
app.include_router(user.router, prefix="/api")
app.include_router(positions.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(ws.router)

_upload_dir = os.path.abspath(settings.upload_dir)
os.makedirs(_upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=_upload_dir), name="uploads")


@app.get("/health")
def health():
    return {"status": "ok"}
