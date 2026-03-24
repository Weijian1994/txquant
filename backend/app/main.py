import os
import sys
import logging
from contextlib import asynccontextmanager
import uvicorn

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


from app.config import settings
from app.core.security import get_password_hash
from app.core.cache import cache
from app.models.user import User
from app.services.push_service import PushService
from app.services.price_service_v2 import get_price_service_v2


# 全局服务实例
push_service = None
price_service = None

# 导入API模块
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
    from app.api import ws_v2 as ws
    print("✅ 导入ws_v2模块成功")
except Exception as e:
    print(f"❌ 导入ws_v2模块失败: {e}")

try:
    from app.api import monitor
    print("✅ 导入monitor模块成功")
except Exception as e:
    print(f"❌ 导入monitor模块失败: {e}")

try:
    from app.api import push_simple as push
    print("✅ 导入push模块成功")
except Exception as e:
    print(f"❌ 导入push模块失败: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    global push_service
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
    
    # 初始化推送服务
    try:
        # 从文件读取VAPID私钥
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vapid_keys.txt"), "r") as f:
            content = f.read()
            private_key_start = content.find("-----BEGIN EC PRIVATE KEY-----")
            private_key_end = content.find("-----END EC PRIVATE KEY-----")
            
            # 如果没找到EC私钥，尝试查找普通私钥格式
            if private_key_start == -1 or private_key_end == -1:
                private_key_start = content.find("-----BEGIN PRIVATE KEY-----")
                private_key_end = content.find("-----END PRIVATE KEY-----")
                
            if private_key_start != -1 and private_key_end != -1:
                private_key = content[private_key_start:private_key_end + 26]
                push_service = PushService(private_key)
                logger.info("推送服务初始化成功")
            else:
                logger.warning("未找到VAPID私钥，推送服务将不可用")
    except Exception as e:
        logger.error(f"推送服务初始化失败: {e}")
    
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
    
    # 启动定时任务调度器（合规备份）
    try:
        from app.core.scheduler import start_scheduler
        start_scheduler()
    except Exception as e:
        logger.error(f"定时任务调度器启动失败: {e}")
    
    # 初始化价格服务 V2（异步订阅模式）
    global price_service
    try:
        price_service = get_price_service_v2()
        await price_service.start()
        logger.info("价格服务 V2 初始化成功")
    except Exception as e:
        logger.error(f"价格服务初始化失败: {e}")
    
    yield
    
    # 停止系统监控
    try:
        from app.core.monitor import monitor
        monitor.stop_monitoring()
        logger.info("系统监控已停止")
    except Exception as e:
        logger.error(f"系统监控停止失败: {e}")
    
    # 停止定时任务调度器
    try:
        from app.core.scheduler import stop_scheduler
        stop_scheduler()
    except Exception as e:
        logger.error(f"定时任务调度器停止失败: {e}")
    
    # 关闭Redis连接
    logger.info("关闭Redis连接...")
    cache.close()
    
    # 停止价格服务
    try:
        if price_service:
            await price_service.stop()
            logger.info("价格服务已停止")
    except Exception as e:
        logger.error(f"价格服务停止失败: {e}")
    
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

# 添加全局异常处理
from utils.error_handler import handle_error
from fastapi import Request
from fastapi.responses import JSONResponse

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理"""
    http_exception = handle_error(exc)
    return JSONResponse(
        status_code=http_exception.status_code,
        content=http_exception.detail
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
    app.include_router(monitor.router, prefix="/api")
except NameError:
    print("⚠️ 监控模块未加载，跳过注册")

# 条件导入push模块
try:
    app.include_router(push.router, prefix="/api")
except NameError:
    print("⚠️ 推送模块未加载，跳过注册")

_upload_dir = os.path.abspath(settings.upload_dir)
os.makedirs(_upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=_upload_dir), name="uploads")

# 挂载静态文件目录，用于访问测试页面
static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir, html=True), name="static")


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    import os
    # 检查是否存在SSL证书
    key_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "key.pem")
    cert_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cert.pem")
    
    if os.path.exists(key_path) and os.path.exists(cert_path):
        print("使用SSL证书启动HTTPS服务")
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=8000,
            ssl_keyfile=key_path,
            ssl_certfile=cert_path
        )
    else:
        print("未找到SSL证书，使用HTTP服务")
        uvicorn.run("app.main:app", host="0.0.0.0", port=8000)
