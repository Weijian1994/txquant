import os
import sys
import time
import logging
import asyncio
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
    print("Success: auth module imported")
except Exception as e:
    print(f"Error: auth module import failed: {e}")

try:
    from app.api import dashboard
    print("Success: dashboard module imported")
except Exception as e:
    print(f"Error: dashboard module import failed: {e}")

try:
    from app.api import strategies
    print("Success: strategies module imported")
except Exception as e:
    print(f"Error: strategies module import failed: {e}")

try:
    from app.api import account
    print("Success: account module imported")
except Exception as e:
    print(f"Error: account module import failed: {e}")



try:
    from app.api import backtest
    print("Success: backtest module imported")
except Exception as e:
    print(f"Error: backtest module import failed: {e}")

try:
    from app.api import user
    print("Success: user module imported")
except Exception as e:
    print(f"Error: user module import failed: {e}")

try:
    from app.api import positions
    print("Success: positions module imported")
except Exception as e:
    print(f"Error: positions module import failed: {e}")

try:
    from app.api import orders
    print("Success: orders module imported")
except Exception as e:
    print(f"Error: orders module import failed: {e}")

try:
    from app.api import ws_v2 as ws
    print("Success: ws_v2 module imported")
except Exception as e:
    print(f"Error: ws_v2 module import failed: {e}")

try:
    from app.api import monitor
    print("Success: monitor module imported")
except Exception as e:
    print(f"Error: monitor module import failed: {e}")

try:
    from app.api import push_simple as push
    print("Success: push module imported")
except Exception as e:
    print(f"Error: push module import failed: {e}")

try:
    from app.api import trading_record
    print("Success: trading_record module imported")
except Exception as e:
    print(f"Error: trading_record module import failed: {e}")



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
            end_tag = "-----END EC PRIVATE KEY-----"
            private_key_end = content.find(end_tag)
            
            # 如果没找到EC私钥，尝试查找普通私钥格式
            if private_key_start == -1 or private_key_end == -1:
                private_key_start = content.find("-----BEGIN PRIVATE KEY-----")
                end_tag = "-----END PRIVATE KEY-----"
                private_key_end = content.find(end_tag)
                
            if private_key_start != -1 and private_key_end != -1:
                private_key = content[private_key_start : private_key_end + len(end_tag)]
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
    
    # 自动启动策略引擎 (如果未在运行)
    try:
        import psutil
        import subprocess
        engine_running = False
        for proc in psutil.process_iter(['cmdline']):
            try:
                cmdline = proc.info.get('cmdline')
                if cmdline and 'engine.runner' in ' '.join(cmdline):
                    engine_running = True
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        if not engine_running:
            logger.info("检测到策略引擎未运行，正在自动拉起...")
            # 获取当前 python 解释器路径
            python_exe = sys.executable
            # 启动引擎进程，设置为独立的进程组，避免随 API 重启而被杀掉
            subprocess.Popen(
                [python_exe, "-m", "engine.runner"],
                cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                env={**os.environ, "PYTHONPATH": "."},
                # 在 Windows 上使用 CREATE_NO_WINDOW 隐藏控制台，在 Linux 上使用默认行为
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            logger.info("策略引擎后台进程已拉起")
        else:
            logger.info("策略引擎已在运行中")
    except Exception as e:
        logger.error(f"自动启动策略引擎失败: {e}")
    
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
    # 在测试环境下跳过，避免 TQSDK 资源回收导致 Event loop is closed 错误
    is_testing = "pytest" in sys.modules
    if not is_testing:
        global price_service
        try:
            price_service = get_price_service_v2()
            # 将 start 移到后台，不阻塞 lifespan 完成
            asyncio.create_task(price_service.start())
            logger.info("价格服务 V2 任务已提交到后台")
        except Exception as e:
            logger.error(f"价格服务初始化失败: {e}")
    else:
        logger.info("测试环境：跳过价格服务 V2 初始化")
    
    # 自动启动交易引擎（模拟盘）
    if settings.auto_start_trading_engine and not is_testing:
        try:
            from executor.future_executor import get_executor
            from app.core.encrypt import decrypt_account_password
            
            executor = get_executor()
            # 使用配置文件中的模拟盘账号
            connected = executor.connect(
                settings.future_sim_account_id,
                settings.future_sim_password,
                is_sim=True,
                future_company=settings.tq_future_company
            )
            if connected:
                logger.info("交易引擎自动启动成功")
            else:
                logger.warning("交易引擎自动启动失败")
        except Exception as e:
            logger.error(f"交易引擎自动启动失败: {e}")
    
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
    
    # 停止 WebSocket 更新任务
    try:
        from app.api.ws_v2 import stop_periodic_data_update
        await stop_periodic_data_update()
    except Exception as e:
        logger.error(f"WebSocket 停止失败: {e}")
    
    # 系统关闭
    logger.info("系统正在关闭...")
    logger.info("系统已关闭")


app = FastAPI(title="天行量化", version="0.1.0", lifespan=lifespan)

@app.get("/health")
async def health_check_main():
    return {"status": "ok", "timestamp": time.time()}

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 添加全局异常处理
from utils.error_handler import handle_error
from fastapi import Request
from fastapi.responses import JSONResponse

@app.middleware("http")
async def db_session_middleware(request: Request, call_next):
    # 静态文件路径跳过数据库会话
    if request.url.path.startswith("/static") or request.url.path.startswith("/uploads"):
        return await call_next(request)
        
    db = None
    try:
        db = SessionLocal()
        request.state.db = db
        # 记录请求路径以便调试
        # logger.debug(f"Request: {request.method} {request.url.path}")
        response = await call_next(request)
        return response
    except Exception as e:
        logger.error(f"Middleware error for {request.url.path}: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return JSONResponse(
            status_code=500,
            content={"code": 500, "msg": f"Internal server error: {str(e)}", "data": None}
        )
    finally:
        if db:
            db.close()

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理"""
    http_exception = handle_error(exc)
    return JSONResponse(
        status_code=http_exception.status_code,
        content=http_exception.detail
    )

app.include_router(dashboard.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(strategies.router, prefix="/api")
app.include_router(account.router, prefix="/api")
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

# 条件导入trading_record模块
try:
    app.include_router(trading_record.router, prefix="/api")
except NameError:
    print("⚠️ 交易记录模块未加载，跳过注册")



_upload_dir = os.path.abspath(settings.upload_dir)
os.makedirs(_upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=_upload_dir), name="uploads")

# 挂载静态文件目录，用于访问测试页面
static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir, html=True), name="static")





if __name__ == "__main__":
    import os
    import argparse
    
    # 解析命令行参数
    parser = argparse.ArgumentParser(description="启动后端服务")
    parser.add_argument("--port", type=int, default=8000, help="服务端口")
    args = parser.parse_args()
    
    # 检查是否存在SSL证书
    key_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "key.pem")
    cert_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cert.pem")
    
    if os.path.exists(key_path) and os.path.exists(cert_path):
        print(f"使用SSL证书启动HTTPS服务，端口: {args.port}")
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=args.port,
            ssl_keyfile=key_path,
            ssl_certfile=cert_path
        )
    else:
        print(f"未找到SSL证书，使用HTTP服务，端口: {args.port}")
        uvicorn.run("app.main:app", host="0.0.0.0", port=args.port)
