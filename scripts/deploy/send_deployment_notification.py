#!/usr/bin/env python3
"""
部署通知脚本
用于发送部署相关的告警通知
"""

import sys
import time
from datetime import datetime

# 添加项目根目录到 Python 路径
from pathlib import Path

backend_path = Path(__file__).parent.parent.parent / 'backend'
sys.path.insert(0, str(backend_path))
print(f"添加后端路径到 Python 路径: {backend_path}")

# 检查路径是否存在
if not backend_path.exists():
    print(f"错误: 后端路径不存在: {backend_path}")
    sys.exit(1)

# 检查 app 模块是否存在
app_path = backend_path / 'app'
if not app_path.exists():
    print(f"错误: app 模块路径不存在: {app_path}")
    sys.exit(1)

try:
    from app.core.alert import notifier
    print("成功导入告警模块")
except Exception as e:
    print(f"导入告警模块失败: {e}")
    # 打印 Python 路径
    print(f"Python 路径: {sys.path}")
    sys.exit(1)


def send_deployment_start(version):
    """发送部署开始通知"""
    try:
        notifier.alert_deployment_start(version)
        print(f"部署开始通知已发送: {version}")
    except Exception as e:
        print(f"发送部署开始通知失败: {e}")


def send_deployment_success(version, duration):
    """发送部署成功通知"""
    try:
        notifier.alert_deployment_success(version, duration)
        print(f"部署成功通知已发送: {version}, 耗时: {duration:.2f}秒")
    except Exception as e:
        print(f"发送部署成功通知失败: {e}")


def send_deployment_failure(version, error):
    """发送部署失败通知"""
    try:
        notifier.alert_deployment_failure(version, error)
        print(f"部署失败通知已发送: {version}, 错误: {error}")
    except Exception as e:
        print(f"发送部署失败通知失败: {e}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python send_deployment_notification.py <status> <version> [error|duration]")
        print("status: start|success|failure")
        print("version: 部署版本")
        print("error: 失败原因 (仅当 status=failure 时需要)")
        print("duration: 部署耗时 (仅当 status=success 时需要)")
        sys.exit(1)
    
    status = sys.argv[1]
    version = sys.argv[2]
    
    if status == "start":
        send_deployment_start(version)
    elif status == "success":
        if len(sys.argv) < 4:
            print("错误: 成功状态需要提供部署耗时")
            sys.exit(1)
        duration = float(sys.argv[3])
        send_deployment_success(version, duration)
    elif status == "failure":
        if len(sys.argv) < 4:
            print("错误: 失败状态需要提供错误信息")
            sys.exit(1)
        error = sys.argv[3]
        send_deployment_failure(version, error)
    else:
        print(f"错误: 未知状态: {status}")
        sys.exit(1)
