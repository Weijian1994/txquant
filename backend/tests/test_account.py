"""
账户管理测试用例
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.db import Base, get_db
from app.models.user import User
from app.core.security import get_password_hash

# 创建测试数据库引擎
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 测试前创建表
@pytest.fixture(scope="module")
def setup_database():
    Base.metadata.create_all(bind=engine)
    # 创建测试用户
    db = TestingSessionLocal()
    user = User(username="testuser", password_hash=get_password_hash("testpassword"))
    db.add(user)
    db.commit()
    db.close()
    yield
    # 测试后删除表
    Base.metadata.drop_all(bind=engine)

# 测试客户端
@pytest.fixture(scope="module")
def client(setup_database):
    # 覆盖get_db依赖，使用测试数据库
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()
    
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)

# 获取测试用户的token
@pytest.fixture(scope="module")
def token(client):
    response = client.post("/api/auth/login", json={"username": "testuser", "password": "testpassword"})
    print("Login response:", response.json())
    return response.json()["data"]["token"]

# 测试获取账户摘要
def test_get_account_summary(client, token):
    response = client.get("/api/account/summary", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["code"] == 0
    assert "total_asset" in response.json()["data"]
    assert "today_pnl" in response.json()["data"]

# 测试获取期货账户
def test_get_future_account(client, token):
    response = client.get("/api/account/future", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["code"] == 0
    assert "account_id" in response.json()["data"]
    assert "mode" in response.json()["data"]

# 测试更新期货账户（格式错误）
def test_update_future_account_invalid_format(client, token):
    response = client.put("/api/account/future", headers={"Authorization": f"Bearer {token}"}, json={
        "account_id": "invalid_format",
        "password": "123456",
        "mode": "sim",
        "login_pwd": "testpassword"
    })
    assert response.status_code == 422

# 测试更新期货账户（格式正确）
def test_update_future_account_valid_format(client, token):
    response = client.put("/api/account/future", headers={"Authorization": f"Bearer {token}"}, json={
        "account_id": "SHFE.CU2209",
        "password": "123456",
        "mode": "sim",
        "login_pwd": "testpassword"
    })
    assert response.status_code == 200
    assert response.json()["code"] == 0

# 测试获取股票账户
def test_get_stock_account(client, token):
    response = client.get("/api/account/stock", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["code"] == 0
    assert "account_id" in response.json()["data"]
    assert "mode" in response.json()["data"]

# 测试更新股票账户（格式错误）
def test_update_stock_account_invalid_format(client, token):
    response = client.put("/api/account/stock", headers={"Authorization": f"Bearer {token}"}, json={
        "account_id": "invalid_format",
        "password": "123456",
        "mode": "sim",
        "login_pwd": "testpassword"
    })
    assert response.status_code == 422

# 测试更新股票账户（格式正确）
def test_update_stock_account_valid_format(client, token):
    response = client.put("/api/account/stock", headers={"Authorization": f"Bearer {token}"}, json={
        "account_id": "600000",
        "password": "123456",
        "mode": "sim",
        "login_pwd": "testpassword"
    })
    assert response.status_code == 200
    assert response.json()["code"] == 0
