import os
import sys
import time
import logging
import asyncio
from contextlib import asynccontextmanager
import uvicorn

if sys.platform.startswith("win"):
    if "PYTEST_CURRENT_TEST" not in os.environ:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass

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
logger.info("开始导入API模块...")
try:
    from app.api import auth
    logger.info("Success: auth module imported")
except Exception as e:
    logger.error(f"Error: auth module import failed: {e}")

try:
    from app.api import dashboard
    logger.info("Success: dashboard module imported")
except Exception as e:
    logger.error(f"Error: dashboard module import failed: {e}")

try:
    from app.api import strategies
    logger.info("Success: strategies module imported")
except Exception as e:
    logger.error(f"Error: strategies module import failed: {e}")

try:
    from app.api import account
    logger.info("Success: account module imported")
except Exception as e:
    logger.error(f"Error: account module import failed: {e}")



try:
    from app.api import backtest
    logger.info("Success: backtest module imported")
except Exception as e:
    logger.error(f"Error: backtest module import failed: {e}")

try:
    from app.api import user
    logger.info("Success: user module imported")
except Exception as e:
    logger.error(f"Error: user module import failed: {e}")

try:
    from app.api import positions
    logger.info("Success: positions module imported")
except Exception as e:
    logger.error(f"Error: positions module import failed: {e}")

try:
    from app.api import orders
    logger.info("Success: orders module imported")
except Exception as e:
    logger.error(f"Error: orders module import failed: {e}")

try:
    from app.api import ws_v2 as ws
    logger.info("Success: ws_v2 module imported")
except Exception as e:
    logger.error(f"Error: ws_v2 module import failed: {e}")

try:
    from app.api import monitor
    logger.info("Success: monitor module imported")
except Exception as e:
    logger.error(f"Error: monitor module import failed: {e}")

try:
    from app.api import push_simple as push
    logger.info("Success: push module imported")
except Exception as e:
    logger.error(f"Error: push module import failed: {e}")

try:
    from app.api import trading_record
    logger.info("Success: trading_record module imported")
except Exception as e:
    logger.error(f"Error: trading_record module import failed: {e}")

try:
    from app.api import trades
    logger.info("Success: trades module imported")
except Exception as e:
    logger.error(f"Error: trades module import failed: {e}")

try:
    from app.api import orders_v2
    logger.info("Success: orders_v2 module imported")
except Exception as e:
    logger.error(f"Error: orders_v2 module import failed: {e}")

try:
    from app.api import engine_control
    logger.info("Success: engine_control module imported")
except Exception as e:
    logger.error(f"Error: engine_control module import failed: {e}")



@asynccontextmanager
async def lifespan(app: FastAPI):
    global push_service
    # 初始化日志
    setup_logging()
    logger.info("System starting...")
    
    try:
        import app.models
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        logger.error(f"Database init failed: {e}")
        raise
    db = SessionLocal()
    try:
        first_user = db.query(User).first()

        if first_user is None:
            username = (settings.initial_username or "admin").strip()
            password = (settings.initial_password or "").strip()
            if username and password:
                db.add(User(username=username, password_hash=get_password_hash(password)))
                db.commit()
                logger.info(f"Created initial user: {username}")
                first_user = db.query(User).first()

        try:
            if first_user is not None:
                from app.models.account import FutureAccount, FutureMode
                from app.core.encrypt import encrypt_account_password

                fa = db.query(FutureAccount).filter(FutureAccount.user_id == first_user.id).first()
                if fa is None and settings.future_real_account_id and settings.future_real_password:
                    future_company = (settings.tq_future_company or "").strip() or None
                    db.add(
                        FutureAccount(
                            user_id=first_user.id,
                            account_id=str(settings.future_real_account_id),
                            password_encrypted=encrypt_account_password(str(settings.future_real_password)),
                            future_company=future_company,
                            mode=FutureMode.real,
                        )
                    )
                    db.commit()
        except Exception:
            pass
    finally:
        db.close()
    
    # 初始化推送服务
    try:
        key_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vapid_keys.txt")
        if not os.path.exists(key_path):
            logger.warning("VAPID key file not found; push service disabled")
            raise FileNotFoundError(key_path)
        with open(key_path, "r", encoding="utf-8") as f:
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
                logger.info("Push service initialized")
            else:
                logger.warning("VAPID private key not found; push service disabled")
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.error(f"Push service init failed: {e}")
    
    # 方便确认 .env 是否生效（登录限流开/关）
    limit = "enabled" if getattr(settings, "login_rate_limit_enabled", False) else "disabled"
    logger.info(f"Login rate limit: {limit}")
    
    # 启动系统监控
    try:
        from app.core.monitor import monitor
        monitor.start_monitoring()
        logger.info("System monitor started")
    except Exception as e:
        logger.error(f"System monitor start failed: {e}")
    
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
            logger.info("Strategy engine not running; starting...")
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
            logger.info("Strategy engine started")
        else:
            logger.info("Strategy engine already running")
    except Exception as e:
        logger.error(f"Auto start strategy engine failed: {e}")
    
    # 初始化Redis缓存
    logger.info("Initializing Redis cache...")
    cache.init()

    is_testing = (getattr(settings, "app_env", "dev") == "test") or ("PYTEST_CURRENT_TEST" in os.environ) or ("pytest" in sys.modules)
    
    # 启动定时任务调度器（合规备份）
    if not is_testing:
        try:
            from app.core.scheduler import start_scheduler
            start_scheduler()
        except Exception as e:
            logger.error(f"Scheduler start failed: {e}")
    
    # 初始化价格服务 V2（异步订阅模式）
    # 在测试环境下跳过，避免 TQSDK 资源回收导致 Event loop is closed 错误
    if not is_testing:
        global price_service
        try:
            price_service = get_price_service_v2()
            # 将 start 移到后台，不阻塞 lifespan 完成
            asyncio.create_task(price_service.start())
            logger.info("Price service v2 started in background")
        except Exception as e:
            logger.error(f"Price service init failed: {e}")
    else:
        logger.info("Test env: skip price service v2 init")
    
    def _auto_start_trading_engine_sync():
        try:
            from executor.future_executor import get_executor
            from app.models.account import FutureAccount

            executor = get_executor()

            db = SessionLocal()
            try:
                future_account = db.query(FutureAccount).filter(FutureAccount.mode == "real").first()
                if future_account and future_account.account_id and future_account.future_company:
                    try:
                        aid = str(future_account.account_id)
                        aid_masked = aid if len(aid) <= 4 else ("*" * (len(aid) - 4) + aid[-4:])
                    except Exception:
                        aid_masked = "****"
                    logger.info(f"发现用户绑定的实盘账户: {aid_masked}, 期货公司: {future_account.future_company}")

                    password = None
                    if future_account.password_encrypted:
                        try:
                            from app.core.encrypt import decrypt_account_password
                            password = decrypt_account_password(future_account.password_encrypted)
                            logger.info("成功从数据库解密实盘账户密码")
                        except Exception as e:
                            logger.warning(f"无法解密实盘账户密码: {e}")

                    if not password:
                        if settings.future_real_password:
                            password = settings.future_real_password
                            logger.warning("使用配置中的实盘密码")
                        else:
                            logger.error("实盘密码缺失，跳过自动连接")
                            password = None

                    if password:
                        connected = executor.connect(
                            future_account.account_id,
                            password,
                            is_sim=False,
                            future_company=future_account.future_company
                        )
                        if connected:
                            logger.info("Trading engine auto-start success (实盘模式)")
                        else:
                            logger.error("Trading engine auto-start failed (实盘模式)")
                elif settings.future_sim_account_id and settings.future_sim_password:
                    logger.info("未发现用户绑定的实盘账户，使用模拟盘账号连接")
                    connected = executor.connect(
                        settings.future_sim_account_id,
                        settings.future_sim_password,
                        is_sim=True,
                        future_company=settings.tq_future_company
                    )
                    if connected:
                        logger.info("Trading engine auto-start success (模拟盘模式)")
                    else:
                        logger.warning("Trading engine auto-start failed")
                else:
                    logger.warning("Sim account credentials not configured; skip trading engine auto-start")
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Trading engine auto-start exception: {e}")

    logger.info(f"Trading engine auto-start configuration: auto_start_trading_engine={settings.auto_start_trading_engine}, trading_enabled={settings.trading_enabled}, is_testing={is_testing}")
    if settings.auto_start_trading_engine and settings.trading_enabled and not is_testing:
        asyncio.create_task(asyncio.to_thread(_auto_start_trading_engine_sync))
        logger.info("Trading engine auto-start scheduled in background")
    else:
        logger.info("Trading engine auto-start disabled by configuration")
    
    yield
    
    # 停止系统监控
    try:
        from app.core.monitor import monitor
        monitor.stop_monitoring()
        logger.info("System monitor stopped")
    except Exception as e:
        logger.error(f"System monitor stop failed: {e}")
    
    # 停止定时任务调度器
    try:
        from app.core.scheduler import stop_scheduler
        stop_scheduler()
    except Exception as e:
        logger.info(f"Scheduler stop skipped: {e}")
    
    # 关闭Redis连接
    logger.info("Closing Redis connection...")
    cache.close()
    
    # 停止价格服务
    try:
        if price_service:
            await price_service.stop()
            logger.info("Price service stopped")
    except Exception as e:
        logger.error(f"Price service stop failed: {e}")
    
    # 停止 WebSocket 更新任务
    try:
        from app.api.ws_v2 import stop_periodic_data_update
        await stop_periodic_data_update()
    except Exception as e:
        logger.error(f"WebSocket stop failed: {e}")
    
    # 系统关闭
    logger.info("System shutting down...")
    logger.info("System stopped")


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

# 条件导入dashboard模块
try:
    app.include_router(dashboard.router, prefix="/api")
except NameError:
    print("仪表板模块未加载，跳过注册")
# 条件导入auth模块
try:
    app.include_router(auth.router, prefix="/api")
except NameError:
    print("⚠️ 认证模块未加载，跳过注册")
# 条件导入strategies模块
try:
    app.include_router(strategies.router, prefix="/api")
except NameError:
    print("⚠️ 策略模块未加载，跳过注册")
# 条件导入account模块
try:
    app.include_router(account.router, prefix="/api")
except NameError:
    print("⚠️ 账户模块未加载，跳过注册")
# 条件导入backtest模块
try:
    app.include_router(backtest.router, prefix="/api")
except NameError:
    print("⚠️ 回测模块未加载，跳过注册")
# 条件导入user模块
try:
    app.include_router(user.router, prefix="/api")
except NameError:
    print("⚠️ 用户模块未加载，跳过注册")
# 条件导入positions模块
try:
    app.include_router(positions.router, prefix="/api")
except NameError:
    print("⚠️ 持仓模块未加载，跳过注册")
# 条件导入orders模块
try:
    app.include_router(orders.router, prefix="/api")
except NameError:
    print("⚠️ 订单模块未加载，跳过注册")
# 条件导入ws模块
try:
    app.include_router(ws.router)
except NameError:
    print("⚠️ WebSocket模块未加载，跳过注册")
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

# 条件导入trades模块
try:
    app.include_router(trades.router, prefix="/api")
except NameError:
    print("⚠️ 成交记录模块未加载，跳过注册")

# 条件导入orders_v2模块
try:
    app.include_router(orders_v2.router, prefix="/api")
except NameError:
    print("⚠️ 委托单记录模块未加载，跳过注册")

# 条件导入engine_control模块
try:
    app.include_router(engine_control.router, prefix="/api")
    app.include_router(engine_control.router_control, prefix="/api")
except NameError:
    print("⚠️ 引擎控制模块未加载，跳过注册")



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
