import pytest
import os
import io
from app.models.user import User
from app.core.security import get_password_hash

def test_dashboard_data(client, token):
    """测试仪表盘聚合数据接口"""
    r = client.get("/api/dashboard", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    data = r.json()
    assert data["code"] == 0
    assert "summary" in data["data"]
    assert "future" in data["data"]
    assert "stock" in data["data"]
    assert "strategies" in data["data"]
    assert "positions" in data["data"]

def test_register_password_complexity(client):
    """测试注册接口密码复杂度校验"""
    # 长度不够 (Pydantic min_length=6, 我们的逻辑 min_length=8)
    # 6个字符，通过 Pydantic 但不通过我们的逻辑
    r = client.post("/api/auth/register", json={"username": "testuser1", "password": "Pwd1!"})
    if r.status_code == 422:
        # Pydantic 拦截了 (长度 < 6)
        pass
    else:
        assert r.json()["code"] == 1002
        
    # 7个字符，通过 Pydantic 但不通过我们的逻辑
    r = client.post("/api/auth/register", json={"username": "testuser2", "password": "Pwd123!"})
    assert r.json()["code"] == 1002
    
    # 缺少大写
    r = client.post("/api/auth/register", json={"username": "testuser3", "password": "password1!"})
    assert r.json()["code"] == 1002
    
    # 缺少数字
    r = client.post("/api/auth/register", json={"username": "testuser4", "password": "Password!"})
    assert r.json()["code"] == 1002
    
    # 成功注册 (Password123!)
    import time
    unique_user = f"testuser_{int(time.time())}"
    r = client.post("/api/auth/register", json={"username": unique_user, "password": "Password123!"})
    assert r.json()["code"] == 0

def test_avatar_upload_security(client, token):
    """测试头像上传安全校验"""
    # 1. 测试不支持的扩展名
    files = {'file': ('test.txt', b'fake content', 'text/plain')}
    r = client.post("/api/user/avatar", files=files, headers={"Authorization": f"Bearer {token}"})
    assert r.json()["code"] == 400
    assert "不支持的文件格式" in r.json()["msg"]
    
    # 2. 测试文件大小限制 (2MB)
    large_content = b"a" * (2 * 1024 * 1024 + 100)
    files = {'file': ('test.png', large_content, 'image/png')}
    r = client.post("/api/user/avatar", files=files, headers={"Authorization": f"Bearer {token}"})
    assert r.json()["code"] == 400
    assert "文件大小超过限制" in r.json()["msg"]
    
    # 3. 正常上传
    files = {'file': ('test.png', b'fake image data', 'image/png')}
    r = client.post("/api/user/avatar", files=files, headers={"Authorization": f"Bearer {token}"})
    assert r.json()["code"] == 0
    assert "avatar" in r.json()["data"]

def test_compliance_upload_security(client, token):
    """测试合规文件上传安全校验"""
    # 1. 测试不支持的扩展名
    files = {'file': ('test.exe', b'fake content', 'application/octet-stream')}
    r = client.post("/api/compliance/future/test-record", files=files, headers={"Authorization": f"Bearer {token}"})
    assert r.json()["code"] == 400
    
    # 2. 测试文件大小限制 (10MB)
    large_content = b"a" * (10 * 1024 * 1024 + 100)
    files = {'file': ('test.pdf', large_content, 'application/pdf')}
    r = client.post("/api/compliance/future/test-record", files=files, headers={"Authorization": f"Bearer {token}"})
    assert r.json()["code"] == 400
    
    # 3. 正常上传 PDF
    files = {'file': ('test.pdf', b'fake pdf data', 'application/pdf')}
    r = client.post("/api/compliance/future/test-record", files=files, headers={"Authorization": f"Bearer {token}"})
    assert r.json()["code"] == 0
