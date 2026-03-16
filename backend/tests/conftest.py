"""
pytest 配置。使用独立测试库，避免污染开发库。
"""
import os
import sys

# 添加backend目录到Python搜索路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# 在导入 app 前设置，使测试使用独立 DB 文件
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_txquant.db")

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def token(client):
    """登录获取 token，供需认证的接口使用。"""
    r = client.post("/api/auth/login", json={"username": "alex", "password": "123456"})
    assert r.status_code == 200
    data = r.json()
    assert data.get("code") == 0 and data.get("data", {}).get("token")
    return data["data"]["token"]
