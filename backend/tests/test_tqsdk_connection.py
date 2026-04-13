"""
TQSDK 连接检查（可选的在线测试）
默认跳过；如需运行设置：
- TQSDK_LIVE_TESTS=1
- TQSDK_TEST_USER / TQSDK_TEST_PASS
"""

import os
import pytest


@pytest.mark.skipif(os.environ.get("TQSDK_LIVE_TESTS") != "1", reason="需要真实 TQSDK 在线测试，默认跳过")
def test_tqsdk_connection():
    account_id = os.environ.get("TQSDK_TEST_USER")
    password = os.environ.get("TQSDK_TEST_PASS")
    if not account_id or not password:
        pytest.skip("未提供 TQSDK_TEST_USER/TQSDK_TEST_PASS")

    user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
    logs_dir = os.path.join(user_profile, ".tqsdk", "logs")
    os.makedirs(logs_dir, exist_ok=True)

    try:
        from tqsdk import TqAuth
    except ImportError:
        pytest.skip("未安装 tqsdk")

    auth = TqAuth(account_id, password)
    assert auth is not None



