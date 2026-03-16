"""
使用完整URL测试后端API
"""
import requests
import json
import os

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
TEST_USERNAME = os.getenv("TEST_USERNAME", "admin")
TEST_PASSWORD = os.getenv("TEST_PASSWORD", "your-password-here")

def test_login():
    """测试登录接口"""
    print("测试登录接口...")
    url = f"{BASE_URL}/api/auth/login"
    data = {
        "username": TEST_USERNAME,
        "password": TEST_PASSWORD
    }
    
    try:
        response = requests.post(url, json=data, timeout=10)
        print(f"状态码: {response.status_code}")
        print(f"响应: {response.text}")
        
        if response.status_code == 200:
            token = response.json().get('data', {}).get('token')
            print(f"\n获取到token: {token[:20]}...")
            return token
        else:
            print(f"\n登录失败: {response.text}")
            return None
    except Exception as e:
        print(f"请求失败: {e}")
        return None

def test_strategies(token):
    """测试策略列表接口"""
    print("\n测试策略列表接口...")
    url = f"{BASE_URL}/api/strategies"
    headers = {
        "Authorization": f"Bearer {token}"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        print(f"状态码: {response.status_code}")
        print(f"响应: {response.text[:500]}")
        return response.status_code == 200
    except Exception as e:
        print(f"请求失败: {e}")
        return False

if __name__ == "__main__":
    print("=" * 50)
    print("使用完整URL测试后端API")
    print("=" * 50)
    print(f"\n测试地址: {BASE_URL}")
    print("\n使用说明:")
    print("1. 设置环境变量 TEST_USERNAME 和 TEST_PASSWORD")
    print("2. 可以设置 API_BASE_URL 修改测试地址")
    print("=" * 50)
    
    token = test_login()
    
    if token:
        test_strategies(token)
    else:
        print("\n❌ 登录失败")
