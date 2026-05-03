"""
pytest 配置。使用独立测试库，避免污染开发库。
"""
import os
import sys

# 添加backend目录到Python搜索路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# 在导入 app 前设置，使测试使用独立 DB 文件
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_txquant.db")
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("INITIAL_USERNAME", "admin")
os.environ.setdefault("INITIAL_PASSWORD", "Admin123456!")

import pytest
from fastapi.testclient import TestClient

from app.db import engine, Base, SessionLocal
from app.models.user import User
from app.core.security import get_password_hash


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """测试会话开始前创建所有数据库表"""
    # 创建所有表
    import app.models
    Base.metadata.create_all(bind=engine)
    yield
    # 测试会话结束后清理
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    from app.main import app
    
    # 确保测试数据库包含初始测试用户
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "admin").first()
        if not user:
            db.add(User(username="admin", password_hash=get_password_hash("Admin123456!")))
            db.commit()
        else:
            user.password_hash = get_password_hash("Admin123456!")
            db.commit()
    finally:
        db.close()
        
    with TestClient(app) as c:
        yield c


@pytest.fixture
def token(client):
    """登录获取 token，供需认证的接口使用。"""
    r = client.post("/api/auth/login", json={"username": "admin", "password": "Admin123456!"})
    assert r.status_code == 200
    data = r.json()
    assert data.get("code") == 0 and data.get("data", {}).get("token")
    return data["data"]["token"]
