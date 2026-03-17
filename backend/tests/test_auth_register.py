"""
注册功能测试
"""
import pytest


def test_register_success(client):
    """测试注册成功"""
    import uuid
    unique_username = f"testuser_{uuid.uuid4().hex[:8]}"
    r = client.post("/api/auth/register", json={"username": unique_username, "password": "123456"})
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert "token" in (data.get("data") or {})


def test_register_username_exists(client):
    """测试用户名已存在"""
    # 先注册一个用户
    client.post("/api/auth/register", json={"username": "existinguser", "password": "123456"})
    # 再次尝试注册相同的用户名
    r = client.post("/api/auth/register", json={"username": "existinguser", "password": "123456"})
    assert r.status_code == 200
    assert r.json().get("code") == 1001


def test_register_password_too_short(client):
    """测试密码太短"""
    r = client.post("/api/auth/register", json={"username": "newuser", "password": "123"})
    assert r.status_code == 422
