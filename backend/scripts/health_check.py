"""
健康检查脚本 - 检查系统各组件状态
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests
from datetime import datetime

# 设置输出编码为 UTF-8
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr.encoding != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8')


def check_redis():
    """检查 Redis 状态"""
    try:
        from app.core.cache import cache
        cache.init()
        if cache.redis:
            cache.redis.ping()
            return True, "Redis 连接正常"
        else:
            return False, "Redis 未连接（使用内存缓存）"
    except Exception as e:
        return False, f"Redis 连接失败: {e}"


def check_database():
    """检查数据库状态"""
    try:
        from app.db import SessionLocal
        from sqlalchemy import text
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        return True, "数据库连接正常"
    except Exception as e:
        return False, f"数据库连接失败: {e}"


def check_api(url="http://localhost:8000/health"):
    """检查 API 状态"""
    try:
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            return True, f"API 服务正常 (状态码: {response.status_code})"
        else:
            return False, f"API 服务异常 (状态码: {response.status_code})"
    except requests.exceptions.ConnectionError:
        return False, "API 服务未启动"
    except Exception as e:
        return False, f"API 检查失败: {e}"


def check_price_service():
    """检查价格服务状态"""
    try:
        from app.services.price_service_v2 import get_price_service_v2
        ps = get_price_service_v2()
        status = "运行中" if ps.is_running else "已停止"
        symbols = len(ps.subscribed_symbols)
        return True, f"价格服务: {status}, 订阅合约: {symbols}"
    except Exception as e:
        return False, f"价格服务检查失败: {e}"


def run_health_check():
    """运行健康检查"""
    print("=" * 60)
    print(f"系统健康检查 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    
    checks = [
        ("Redis", check_redis),
        ("数据库", check_database),
        ("API 服务", check_api),
        ("价格服务", check_price_service),
    ]
    
    all_passed = True
    for name, check_func in checks:
        try:
            success, message = check_func()
            symbol = "[OK]" if success else "[FAIL]"
            print(f"{symbol} {name}: {message}")
            if not success:
                all_passed = False
        except Exception as e:
            print(f"[FAIL] {name}: 检查异常 - {e}")
            all_passed = False
    
    print("=" * 60)
    if all_passed:
        print("[PASS] 所有检查通过")
        return 0
    else:
        print("[FAIL] 存在异常，请检查")
        return 1


if __name__ == "__main__":
    exit_code = run_health_check()
    sys.exit(exit_code)
