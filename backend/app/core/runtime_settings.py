from __future__ import annotations

from typing import Any, Optional


_RUNTIME_PREFIX = "runtime:"
_DEFAULT_EXPIRE_SECONDS = 30 * 24 * 3600


def _key(name: str) -> str:
    return f"{_RUNTIME_PREFIX}{name}"


def _get(name: str) -> Any:
    try:
        from app.core.cache import cache

        return cache.get(_key(name))
    except Exception:
        return None


def _set(name: str, value: Any, expire: int = _DEFAULT_EXPIRE_SECONDS) -> bool:
    try:
        from app.core.cache import cache

        return bool(cache.set(_key(name), value, expire=expire))
    except Exception:
        return False


def _delete(name: str) -> bool:
    try:
        from app.core.cache import cache

        return bool(cache.delete(_key(name)))
    except Exception:
        return False


def get_runtime_trading_enabled() -> Optional[bool]:
    v = _get("trading_enabled")
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) and v in (0, 1):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in {"true", "1", "yes", "y", "on"}:
            return True
        if s in {"false", "0", "no", "n", "off"}:
            return False
    return None


def get_trading_enabled() -> bool:
    from app.config import settings

    v = get_runtime_trading_enabled()
    return bool(getattr(settings, "trading_enabled", False)) if v is None else bool(v)


def set_trading_enabled(value: Optional[bool], expire: int = _DEFAULT_EXPIRE_SECONDS) -> bool:
    if value is None:
        return _delete("trading_enabled")
    return _set("trading_enabled", bool(value), expire=expire)


def get_runtime_price_service_mode() -> Optional[str]:
    v = _get("price_service_mode")
    if isinstance(v, str) and v.strip():
        return v.strip().lower()
    return None


def get_price_service_mode() -> str:
    from app.config import settings

    v = get_runtime_price_service_mode()
    if v in {"auto", "sim", "real", "off"}:
        return v
    return str(getattr(settings, "price_service_mode", "auto") or "auto").lower()


def set_price_service_mode(value: Optional[str], expire: int = _DEFAULT_EXPIRE_SECONDS) -> bool:
    if value is None:
        return _delete("price_service_mode")
    v = str(value).strip().lower()
    if v not in {"auto", "sim", "real", "off"}:
        raise ValueError("invalid price_service_mode")
    return _set("price_service_mode", v, expire=expire)


def get_runtime_real_trading_mode() -> Optional[str]:
    v = _get("real_trading_mode")
    if isinstance(v, str) and v.strip():
        s = v.strip().lower()
        if s in {"auto", "armed"}:
            return s
    return None


def get_real_trading_mode() -> str:
    from app.config import settings

    v = get_runtime_real_trading_mode()
    if v in {"auto", "armed"}:
        return v
    try:
        return str(getattr(settings, "effective_real_trading_mode", "armed") or "armed").lower()
    except Exception:
        return "armed"


def set_real_trading_mode(value: Optional[str], expire: int = _DEFAULT_EXPIRE_SECONDS) -> bool:
    if value is None:
        return _delete("real_trading_mode")
    v = str(value).strip().lower()
    if v not in {"auto", "armed"}:
        raise ValueError("invalid real_trading_mode")
    return _set("real_trading_mode", v, expire=expire)


def real_trading_requires_arm() -> bool:
    return get_real_trading_mode() != "auto"


def get_runtime_tqsdk_td_url_override() -> Optional[str]:
    v = _get("tqsdk_td_url_override")
    if isinstance(v, str) and v.strip():
        return v.strip()
    return None


def get_tqsdk_td_url_override() -> str:
    from app.config import settings

    v = get_runtime_tqsdk_td_url_override()
    if v is not None:
        return v
    return str(getattr(settings, "tqsdk_td_url_override", "") or "").strip()


def set_tqsdk_td_url_override(value: Optional[str], expire: int = _DEFAULT_EXPIRE_SECONDS) -> bool:
    if value is None or not str(value).strip():
        return _delete("tqsdk_td_url_override")
    return _set("tqsdk_td_url_override", str(value).strip(), expire=expire)


def snapshot() -> dict:
    return {
        "trading_enabled": get_trading_enabled(),
        "price_service_mode": get_price_service_mode(),
        "real_trading_mode": get_real_trading_mode(),
        "tqsdk_td_url_override": (get_tqsdk_td_url_override() or None),
        "runtime_overrides": {
            "trading_enabled": get_runtime_trading_enabled(),
            "price_service_mode": get_runtime_price_service_mode(),
            "real_trading_mode": get_runtime_real_trading_mode(),
            "tqsdk_td_url_override": get_runtime_tqsdk_td_url_override(),
        },
    }

