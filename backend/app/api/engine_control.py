from fastapi import APIRouter, HTTPException, Header
from sqlalchemy.orm import Session
from app.db import get_db
from app.core.security import decode_access_token
import subprocess
import psutil
import os

router = APIRouter(prefix="/engine", tags=["engine"])


def verify_token(authorization: str = Header(...)):
    """验证JWT令牌"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未授权")
    token = authorization.split(" ")[1]
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="无效的令牌")
    return payload


def is_engine_running():
    """检查交易引擎是否正在运行"""
    for proc in psutil.process_iter(['cmdline', 'cwd']):
        try:
            cmdline = proc.info.get('cmdline')
            cwd = proc.info.get('cwd')
            
            # 检查命令行是否包含 'engine.runner'
            if not (cmdline and 'engine.runner' in ' '.join(cmdline)):
                continue
            
            # 检查进程工作目录是否是我们的项目目录
            if cwd and os.path.basename(cwd) == 'backend':
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def start_engine():
    """启动交易引擎"""
    if is_engine_running():
        return True
    
    try:
        # 获取当前 python 解释器路径
        python_exe = os.sys.executable
        # 启动引擎进程，设置为独立的进程组，避免随 API 重启而被杀掉
        subprocess.Popen(
            [python_exe, "-m", "engine.runner"],
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            env={**os.environ, "PYTHONPATH": ".."},
            # 在 Windows 上使用 CREATE_NO_WINDOW 隐藏控制台，在 Linux 上使用默认行为
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        return True
    except Exception:
        return False


def stop_engine():
    """停止交易引擎"""
    if not is_engine_running():
        return True
    
    try:
        for proc in psutil.process_iter(['cmdline', 'cwd']):
            try:
                cmdline = proc.info.get('cmdline')
                cwd = proc.info.get('cwd')
                
                # 检查命令行是否包含 'engine.runner'
                if not (cmdline and 'engine.runner' in ' '.join(cmdline)):
                    continue
                
                # 检查进程工作目录是否是我们的项目目录
                if cwd and os.path.basename(cwd) == 'backend':
                    proc.terminate()
                    proc.wait(timeout=5)
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.TimeoutExpired):
                continue
        return False
    except Exception:
        return False


@router.get("/status")
def get_engine_status(authorization: str = Header(...)):
    """获取交易引擎状态"""
    verify_token(authorization)
    return {
        "status": "running" if is_engine_running() else "stopped"
    }


@router.post("/start")
def start_trading_engine(authorization: str = Header(...)):
    """启动交易引擎"""
    verify_token(authorization)
    if start_engine():
        return {
            "status": "success",
            "message": "交易引擎已启动"
        }
    else:
        raise HTTPException(status_code=500, detail="启动交易引擎失败")


@router.post("/stop")
def stop_trading_engine(authorization: str = Header(...)):
    """停止交易引擎"""
    verify_token(authorization)
    if stop_engine():
        return {
            "status": "success",
            "message": "交易引擎已停止"
        }
    else:
        raise HTTPException(status_code=500, detail="停止交易引擎失败")
