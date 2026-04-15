from fastapi import APIRouter, HTTPException, Header, Depends
from sqlalchemy.orm import Session
from app.db import get_db
from app.core.security import decode_access_token
import subprocess
import psutil
import os
from pathlib import Path
import json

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
            
            # 检查命令行是否包含 'engine.runner'
            if not (cmdline and 'engine.runner' in ' '.join(cmdline)):
                continue
            return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def start_engine():
    """启动交易引擎"""
    if is_engine_running():
        return True
    
    try:
        backend_dir = Path(__file__).resolve().parents[2]
        # 获取当前 python 解释器路径
        python_exe = os.sys.executable
        # 启动引擎进程，设置为独立的进程组，避免随 API 重启而被杀掉
        subprocess.Popen(
            [python_exe, "-m", "engine.runner"],
            cwd=str(backend_dir),
            env={**os.environ, "PYTHONPATH": "."},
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
                
                # 检查命令行是否包含 'engine.runner'
                if not (cmdline and 'engine.runner' in ' '.join(cmdline)):
                    continue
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


@router.get("/diagnostics")
def get_engine_diagnostics(db: Session = Depends(get_db), authorization: str = Header(...)):
    payload = verify_token(authorization)
    user_id = None
    try:
        user_id = int(payload.get("sub"))
    except Exception:
        user_id = None

    def _normalize_cfg(raw) -> dict:
        cfg = raw or {}
        shape = "dict"
        if isinstance(cfg, str):
            shape = "string"
            try:
                cfg = json.loads(cfg)
            except Exception:
                return {}, shape
        if not isinstance(cfg, dict):
            return {}, "unknown"
        nested = cfg.get("config")
        if isinstance(nested, dict):
            shape = f"{shape}+nested"
            merged = dict(nested)
            for k, v in cfg.items():
                if k == "config":
                    continue
                merged[k] = v
            cfg = merged
        return cfg, shape

    engine_running = is_engine_running()

    from app.config import settings
    sim_creds_configured = bool(settings.future_sim_account_id and settings.future_sim_password)

    strategy_info = {"total": 0, "running": 0}
    symbols_info = {"total": 0, "enabled": 0}
    config_shape = None
    future_account_info = {"exists": False, "mode": None, "account_id_set": False}

    try:
        from app.models.strategy import Strategy, StrategyStatus
        from app.models.account import FutureAccount
        q = db.query(Strategy)
        if user_id is not None:
            q = q.filter(Strategy.user_id == user_id)
        strategies = q.all()
        strategy_info["total"] = len(strategies)
        strategy_info["running"] = sum(1 for s in strategies if s.status == StrategyStatus.running)

        if strategies:
            cfg, shape = _normalize_cfg(strategies[0].config)
            config_shape = shape
            symbols = cfg.get("symbols") if isinstance(cfg, dict) else None
            if isinstance(symbols, list):
                symbols_info["total"] = len(symbols)
                symbols_info["enabled"] = sum(1 for x in symbols if isinstance(x, dict) and x.get("enabled") is True)

        if user_id is not None:
            fa = db.query(FutureAccount).filter(FutureAccount.user_id == user_id).first()
            if fa:
                future_account_info["exists"] = True
                future_account_info["mode"] = getattr(fa.mode, "value", fa.mode)
                future_account_info["account_id_set"] = bool(fa.account_id)
    except Exception:
        pass

    executor_connected = None
    try:
        from executor.future_executor import get_executor
        ex = get_executor()
        executor_connected = bool(getattr(ex, "connected", False))
    except Exception:
        executor_connected = None

    notes = []
    if not engine_running:
        notes.append("engine_not_running")
    if strategy_info["running"] == 0:
        notes.append("no_running_strategies")
    if symbols_info["enabled"] == 0:
        notes.append("no_enabled_symbols")
    if not sim_creds_configured and not future_account_info["exists"]:
        notes.append("sim_credentials_missing")

    return {
        "engine_running": engine_running,
        "strategy": strategy_info,
        "symbols": symbols_info,
        "config_shape": config_shape,
        "sim_credentials_configured": sim_creds_configured,
        "future_account": future_account_info,
        "executor_connected": executor_connected,
        "notes": notes,
    }
