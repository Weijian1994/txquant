"""登录失败限流：按 IP 记录失败次数，超过阈值在窗口期内返回 429。"""
import time
from collections import defaultdict
from typing import Optional

from app.config import settings

# in-memory: ip -> list of timestamps (float)
_failures: dict[str, list[float]] = defaultdict(list)
_registrations: dict[str, list[float]] = defaultdict(list)
_LOCK_WINDOW = 900  # 与 config 默认一致，仅用于清理


def _now() -> float:
    return time.time()


def _window() -> int:
    return getattr(settings, "login_rate_limit_window_seconds", 900)


def _max_failures() -> int:
    return getattr(settings, "login_rate_limit_max_failures", 5)


def _max_registrations() -> int:
    return 3  # 15 分钟内最多注册 3 次


def _enabled() -> bool:
    return getattr(settings, "login_rate_limit_enabled", False)


def _trim(ip: str, data: dict[str, list[float]]) -> None:
    cutoff = _now() - _window()
    data[ip] = [t for t in data[ip] if t > cutoff]


def is_blocked(ip: Optional[str]) -> bool:
    """当前 IP 是否因失败次数过多被限制。"""
    if not _enabled() or not ip:
        return False
    _trim(ip, _failures)
    return len(_failures[ip]) >= _max_failures()


def record_failure(ip: Optional[str]) -> None:
    """记录一次登录失败。"""
    if not _enabled() or not ip:
        return
    _trim(ip, _failures)
    _failures[ip].append(_now())


def clear_failures(ip: Optional[str]) -> None:
    """登录成功时清除该 IP 的失败记录。"""
    if ip and ip in _failures:
        del _failures[ip]


def is_registration_limited(ip: Optional[str]) -> bool:
    """当前 IP 是否因注册次数过多被限制。"""
    if not _enabled() or not ip:
        return False
    _trim(ip, _registrations)
    return len(_registrations[ip]) >= _max_registrations()


def record_registration(ip: Optional[str]) -> None:
    """记录一次注册尝试。"""
    if not _enabled() or not ip:
        return
    _trim(ip, _registrations)
    _registrations[ip].append(_now())
