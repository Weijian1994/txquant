from fastapi import APIRouter, HTTPException, Header, Depends, Body
from sqlalchemy.orm import Session
from app.db import get_db
from app.core.security import decode_access_token, verify_password
import subprocess
import psutil
import os
from pathlib import Path
import json

router = APIRouter(prefix="/engine", tags=["engine"])

# 创建一个新的router用于兼容旧路径
router_control = APIRouter(prefix="/engine-control", tags=["engine"])

_ARM_KEY_PREFIX = "engine:trade_arm_next_signal:"

def _is_trade_arm_armed(value) -> bool:
    if isinstance(value, dict):
        return bool(value.get("armed"))
    if isinstance(value, bool):
        return value
    return bool(value)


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
    real_trading_mode = None
    try:
        from app.core.runtime_settings import get_real_trading_mode

        real_trading_mode = get_real_trading_mode()
    except Exception:
        real_trading_mode = None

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

    trade_arm_armed = None
    try:
        from app.core.cache import cache
        if user_id is not None:
            trade_arm_armed = _is_trade_arm_armed(cache.get(f"{_ARM_KEY_PREFIX}{user_id}"))
    except Exception:
        trade_arm_armed = None

    return {
        "engine_running": engine_running,
        "strategy": strategy_info,
        "symbols": symbols_info,
        "config_shape": config_shape,
        "sim_credentials_configured": sim_creds_configured,
        "future_account": future_account_info,
        "executor_connected": executor_connected,
        "real_trading_mode": real_trading_mode,
        "trade_arm_next_signal_open": trade_arm_armed,
        "notes": notes,
    }


@router.get("/trade-arm")
def get_trade_arm_status(db: Session = Depends(get_db), authorization: str = Header(...)):
    payload = verify_token(authorization)
    try:
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(status_code=401, detail="无效的令牌")

    from app.core.cache import cache
    armed = _is_trade_arm_armed(cache.get(f"{_ARM_KEY_PREFIX}{user_id}"))
    return {"armed": armed}


@router.post("/trade-arm")
def set_trade_arm_status(
    body: dict = Body(...),
    db: Session = Depends(get_db),
    authorization: str = Header(...),
):
    payload = verify_token(authorization)
    try:
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(status_code=401, detail="无效的令牌")

    password = (body or {}).get("password") or ""
    armed = bool((body or {}).get("armed"))
    if not password:
        raise HTTPException(status_code=400, detail="缺少密码")

    from app.models.user import User
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=403, detail="密码错误")

    from app.core.cache import cache
    key = f"{_ARM_KEY_PREFIX}{user_id}"
    if armed:
        cache.set(key, {"armed": True, "ts": int(__import__('time').time())}, expire=3600)
    else:
        cache.delete(key)
    return {"armed": armed}


@router.get("/go-live")
def get_go_live_readiness(db: Session = Depends(get_db), authorization: str = Header(...)):
    payload = verify_token(authorization)
    user_id = None
    try:
        user_id = int(payload.get("sub"))
    except Exception:
        user_id = None

    from app.config import settings
    from app.core.runtime_settings import (
        get_price_service_mode,
        get_real_trading_mode,
        get_tqsdk_td_url_override,
        get_trading_enabled,
    )

    def _tcp_check(host: str, port: int, timeout: float = 2.0):
        import socket
        import time

        started = time.time()
        try:
            sock = socket.create_connection((host, port), timeout=timeout)
            sock.close()
            return {"ok": True, "cost_ms": int((time.time() - started) * 1000)}
        except Exception as e:
            return {"ok": False, "cost_ms": int((time.time() - started) * 1000), "error": str(e)[:120]}

    broker_id = str(getattr(settings, "tq_future_company", "") or "").strip()
    td_url_override = str(get_tqsdk_td_url_override() or "").strip() or None
    cfg_url = None
    td_url_from_cfg = None
    cfg_ok = None
    try:
        import json as _json
        from urllib.parse import quote
        from urllib.request import urlopen, Request

        if broker_id:
            cfg_url = f"https://files.shinnytech.com/{quote(broker_id)}.json"
            with urlopen(Request(cfg_url, headers={"User-Agent": "curl/8"}), timeout=5) as r:
                broker_list = _json.loads(r.read())
            td_url_from_cfg = (broker_list.get(broker_id) or {}).get("url")
            cfg_ok = True
    except Exception as e:
        cfg_ok = False
        td_url_from_cfg = None

    td_url_effective = td_url_override or td_url_from_cfg
    trade_gateway = None
    if isinstance(td_url_effective, str) and "://" in td_url_effective:
        hp = td_url_effective.split("://", 1)[1].split("/", 1)[0]
        host = hp.split(":", 1)[0]
        port = int(hp.split(":", 1)[1]) if ":" in hp else 443
        trade_gateway = _tcp_check(host, port)
        trade_gateway["td_url"] = td_url_effective

    db_url = str(os.environ.get("DATABASE_URL") or getattr(settings, "database_url", "") or "")
    sqlite_info = None
    try:
        import sqlite3

        sqlite_path = None
        if db_url.startswith("sqlite:///"):
            sqlite_path = db_url.replace("sqlite:///", "", 1)
        if sqlite_path:
            conn = sqlite3.connect(sqlite_path)
            rows = conn.execute("select name from sqlite_master where type='table' order by name").fetchall()
            conn.close()
            sqlite_info = {"path": sqlite_path, "tables": len(rows)}
    except Exception:
        sqlite_info = None

    stale_db_file = None
    try:
        p = "/app/txquant.db"
        if os.path.exists(p):
            stale_db_file = {"path": p, "size": int(os.path.getsize(p))}
    except Exception:
        stale_db_file = None

    engine_running = is_engine_running()

    sim_creds = bool(getattr(settings, "future_sim_account_id", "") and getattr(settings, "future_sim_password", ""))
    real_creds = bool(getattr(settings, "future_real_account_id", "") and getattr(settings, "future_real_password", ""))
    tq_auth = bool(getattr(settings, "effective_tq_auth_username", "") and getattr(settings, "effective_tq_auth_password", ""))
    real_mode = get_real_trading_mode()

    future_account_db = {"exists": False, "mode": None, "account_id_set": False, "future_company_set": False}
    try:
        from app.models.account import FutureAccount

        if user_id is not None:
            fa = db.query(FutureAccount).filter(FutureAccount.user_id == user_id).first()
            if fa:
                future_account_db["exists"] = True
                future_account_db["mode"] = getattr(fa.mode, "value", fa.mode)
                future_account_db["account_id_set"] = bool(getattr(fa, "account_id", None))
                future_account_db["future_company_set"] = bool(getattr(fa, "future_company", None))
    except Exception:
        pass

    strategy_info = {"total": 0, "running": 0}
    symbols_info = {"total": 0, "enabled": 0}
    try:
        from app.models.strategy import Strategy, StrategyStatus

        q = db.query(Strategy)
        if user_id is not None:
            q = q.filter(Strategy.user_id == user_id)
        strategies = q.all()
        strategy_info["total"] = len(strategies)
        strategy_info["running"] = sum(1 for s in strategies if s.status == StrategyStatus.running)

        if strategies:
            cfg = strategies[0].config
            if isinstance(cfg, str):
                try:
                    cfg = json.loads(cfg)
                except Exception:
                    cfg = {}
            if isinstance(cfg, dict) and isinstance(cfg.get("config"), dict):
                merged = dict(cfg["config"])
                for k, v in cfg.items():
                    if k == "config":
                        continue
                    merged[k] = v
                cfg = merged
            symbols = cfg.get("symbols") if isinstance(cfg, dict) else None
            if isinstance(symbols, list):
                symbols_info["total"] = len(symbols)
                symbols_info["enabled"] = sum(1 for x in symbols if isinstance(x, dict) and x.get("enabled") is True)
    except Exception:
        pass

    is_trading_hours = None
    try:
        from app.utils.market_time import MarketTime

        is_trading_hours = bool(MarketTime.is_trading_hours())
    except Exception:
        is_trading_hours = None

    trade_arm_armed = None
    try:
        from app.core.cache import cache
        if user_id is not None:
            trade_arm_armed = _is_trade_arm_armed(cache.get(f"{_ARM_KEY_PREFIX}{user_id}"))
    except Exception:
        trade_arm_armed = None

    config_ready = True
    reasons = []

    if not engine_running:
        config_ready = False
        reasons.append("engine_not_running")
    if symbols_info["enabled"] == 0:
        config_ready = False
        reasons.append("no_enabled_symbols")
    if strategy_info["running"] == 0:
        config_ready = False
        reasons.append("no_running_strategies")

    if not broker_id:
        config_ready = False
        reasons.append("tq_future_company_missing")
    if not tq_auth:
        config_ready = False
        reasons.append("tq_auth_missing")
    if not real_creds and not (future_account_db["exists"] and future_account_db["account_id_set"]):
        config_ready = False
        reasons.append("future_real_credentials_missing")

    channel_ready = bool(trade_gateway and trade_gateway.get("ok") is True)
    if not channel_ready:
        reasons.append("trade_gateway_unreachable")

    ready_to_switch_auto = bool(config_ready and channel_ready)
    ready_to_trade_now = bool(ready_to_switch_auto and (is_trading_hours is True) and bool(get_trading_enabled()))

    return {
        "ready_to_switch_real_trading_mode_auto": ready_to_switch_auto,
        "ready_to_trade_now": ready_to_trade_now,
        "reasons": reasons,
        "settings": {
            "app_env": str(getattr(settings, "app_env", "") or ""),
            "trading_enabled": bool(get_trading_enabled()),
            "auto_start_trading_engine": bool(getattr(settings, "auto_start_trading_engine", False)),
            "enable_trading_day_check": bool(getattr(settings, "enable_trading_day_check", False)),
            "real_trading_mode": real_mode,
            "trade_arm_next_signal_open": trade_arm_armed,
            "tqsdk_td_url_override": td_url_override,
            "price_service_mode": str(get_price_service_mode() or "auto"),
        },
        "db": {
            "database_url": db_url,
            "sqlite": sqlite_info,
            "stale_db_file": stale_db_file,
        },
        "engine": {
            "engine_running": engine_running,
            "strategy": strategy_info,
            "symbols": symbols_info,
        },
        "credentials": {
            "sim_configured": sim_creds,
            "real_configured": real_creds,
            "tq_auth_configured": tq_auth,
            "future_account_db": future_account_db,
        },
        "network": {
            "broker_id": broker_id,
            "broker_cfg": {"ok": cfg_ok, "url": cfg_url},
            "td_url_from_cfg": td_url_from_cfg,
            "td_url_effective": td_url_effective,
            "trade_gateway": trade_gateway,
        },
        "market": {
            "is_trading_hours": is_trading_hours,
        },
    }


@router.get("/runtime-config")
def get_runtime_config(authorization: str = Header(...)):
    verify_token(authorization)
    from app.core.runtime_settings import snapshot

    return snapshot()


@router.post("/runtime-config")
def set_runtime_config(
    body: dict = Body(...),
    db: Session = Depends(get_db),
    authorization: str = Header(...),
):
    payload = verify_token(authorization)
    try:
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(status_code=401, detail="无效的令牌")

    password = (body or {}).get("password") or ""
    if not password:
        raise HTTPException(status_code=400, detail="缺少密码")

    from app.models.user import User

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=403, detail="密码错误")

    expire = (body or {}).get("expire_seconds")
    try:
        expire = int(expire) if expire is not None else None
    except Exception:
        expire = None
    if expire is None or expire <= 0:
        expire = 30 * 24 * 3600

    from app.core import runtime_settings as rt

    changed = {}
    try:
        if "trading_enabled" in (body or {}):
            v = (body or {}).get("trading_enabled")
            if v is None:
                rt.set_trading_enabled(None, expire=expire)
            else:
                rt.set_trading_enabled(bool(v), expire=expire)
            changed["trading_enabled"] = rt.get_trading_enabled()
        if "price_service_mode" in (body or {}):
            v = (body or {}).get("price_service_mode")
            if v is None:
                rt.set_price_service_mode(None, expire=expire)
            else:
                rt.set_price_service_mode(str(v), expire=expire)
            changed["price_service_mode"] = rt.get_price_service_mode()
        if "real_trading_mode" in (body or {}):
            v = (body or {}).get("real_trading_mode")
            if v is None:
                rt.set_real_trading_mode(None, expire=expire)
            else:
                rt.set_real_trading_mode(str(v), expire=expire)
            changed["real_trading_mode"] = rt.get_real_trading_mode()
        if "tqsdk_td_url_override" in (body or {}):
            v = (body or {}).get("tqsdk_td_url_override")
            rt.set_tqsdk_td_url_override(v, expire=expire)
            changed["tqsdk_td_url_override"] = (rt.get_tqsdk_td_url_override() or None)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    applied = []
    if bool((body or {}).get("apply")):
        try:
            from app.services.price_service_v2 import get_price_service_v2

            ps = get_price_service_v2()
            try:
                ps._tqapi.close() if getattr(ps, "_tqapi", None) else None
            except Exception:
                pass
            try:
                ps._tqapi = None
            except Exception:
                pass
            applied.append("price_service_reconnect_scheduled")
        except Exception:
            pass

    return {"changed": changed, "applied": applied, "effective": rt.snapshot()}


@router.post("/go-live/apply")
def apply_go_live(
    body: dict = Body(...),
    db: Session = Depends(get_db),
    authorization: str = Header(...),
):
    payload = verify_token(authorization)
    try:
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(status_code=401, detail="无效的令牌")

    password = (body or {}).get("password") or ""
    if not password:
        raise HTTPException(status_code=400, detail="缺少密码")

    from app.models.user import User

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(status_code=403, detail="密码错误")

    readiness = get_go_live_readiness(db=db, authorization=authorization)
    if not readiness.get("ready_to_switch_real_trading_mode_auto"):
        raise HTTPException(status_code=409, detail={"msg": "not_ready", "readiness": readiness})

    expire = 30 * 24 * 3600
    from app.core import runtime_settings as rt

    rt.set_real_trading_mode("auto", expire=expire)
    rt.set_price_service_mode("real", expire=expire)
    rt.set_trading_enabled(True, expire=expire)

    try:
        from app.services.price_service_v2 import get_price_service_v2

        ps = get_price_service_v2()
        try:
            ps._tqapi.close() if getattr(ps, "_tqapi", None) else None
        except Exception:
            pass
        try:
            ps._tqapi = None
        except Exception:
            pass
    except Exception:
        pass

    return {"ok": True, "effective": rt.snapshot(), "readiness": readiness}


# 兼容旧路径 /engine-control 的路由
@router_control.get("/go-live")
def go_live_compat(db: Session = Depends(get_db), authorization: str = Header(...)):
    return get_go_live_readiness(db=db, authorization=authorization)


@router_control.post("/go-live/apply")
def go_live_apply_compat(
    body: dict = Body(...),
    db: Session = Depends(get_db),
    authorization: str = Header(...),
):
    return apply_go_live(body=body, db=db, authorization=authorization)
