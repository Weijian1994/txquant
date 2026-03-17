import os
import sys
import logging
from contextlib import asynccontextmanager

# 初始化日志
from app.core.logging import setup_logging
setup_logging()
logger = logging.getLogger(__name__)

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

try:
    from app.api import monitor
    print("✅ 导入monitor模块成功")
except Exception as e:
    print(f"❌ 导入monitor模块失败: {e}")

from app.config import settings
from app.core.security import get_password_hash
from app.core.cache import cache
from app.models.user import User


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 初始化日志
    setup_logging()
    logger.info("系统启动中...")
    
    # 创建数据库表
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).first() is None:
            username = (settings.initial_username or "admin").strip()
            password = (settings.initial_password or "Aimbobox00!?").strip()
            if username and password:
                db.add(User(username=username, password_hash=get_password_hash(password)))
                db.commit()
                logger.info(f"创建初始用户: {username}")
    finally:
        db.close()
    
    # 方便确认 .env 是否生效（登录限流开/关）
    limit = "enabled" if getattr(settings, "login_rate_limit_enabled", False) else "disabled"
    logger.info(f"Login rate limit: {limit}")
    
    # 启动系统监控
    try:
        from app.core.monitor import monitor
        monitor.start_monitoring()
        logger.info("系统监控启动成功")
    except Exception as e:
        logger.error(f"系统监控启动失败: {e}")
    
    # 初始化Redis缓存
    logger.info("初始化Redis缓存...")
    cache.init()
    
    yield
    
    # 停止系统监控
    try:
        from app.core.monitor import monitor
        monitor.stop_monitoring()
        logger.info("系统监控已停止")
    except Exception as e:
        logger.error(f"系统监控停止失败: {e}")
    
    # 关闭Redis连接
    logger.info("关闭Redis连接...")
    cache.close()
    
    # 系统关闭
    logger.info("系统正在关闭...")
    logger.info("系统已关闭")


app = FastAPI(title="天行量化", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(strategies.router, prefix="/api")
app.include_router(account.router, prefix="/api")
app.include_router(compliance.router, prefix="/api")
# 条件导入backtest模块
try:
    app.include_router(backtest.router, prefix="/api")
except NameError:
    print("⚠️ 回测模块未加载，跳过注册")
app.include_router(user.router, prefix="/api")
app.include_router(positions.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(ws.router)
# 条件导入monitor模块
try:
    app.include_router(monitor.router)
except NameError:
    print("⚠️ 监控模块未加载，跳过注册")

_upload_dir = os.path.abspath(settings.upload_dir)
os.makedirs(_upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=_upload_dir), name="uploads")


@app.get("/health")
def health():
    return {"status": "ok"}
