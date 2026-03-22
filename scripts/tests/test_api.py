"""
测试API接口
"""
import requests
import json
import os

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
TEST_USERNAME = os.getenv("TEST_USERNAME", "admin")
TEST_PASSWORD = os.getenv("TEST_PASSWORD", "your-password-here")

def test_health():
    """测试健康检查接口"""
    print("测试健康检查接口...")
    url = f"{BASE_URL}/health"
    response = requests.get(url)
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.json()}")
    return response.status_code == 200

def test_login():
    """测试登录接口"""
    print("\n测试登录接口...")
    url = f"{BASE_URL}/api/auth/login"
    data = {
        "username": TEST_USERNAME,
        "password": TEST_PASSWORD
    }
    response = requests.post(url, json=data)
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.json()}")
    if response.status_code == 200:
        return response.json().get('data', {}).get('token')
    return None

def test_account_connection(token):
    """测试账户连接接口"""
    print("\n测试账户连接接口...")
    url = f"{BASE_URL}/api/account/future/test"
    # 从环境变量读取测试账户信息
    account_id = os.getenv("TEST_ACCOUNT_ID", "")
    account_password = os.getenv("TEST_ACCOUNT_PASSWORD", "")
    
    if not account_id or not account_password:
        print("跳过: 未配置测试账户信息")
        return True
        
    data = {
        "account_id": account_id,
        "password": account_password
    }
    headers = {
        "Authorization": f"Bearer {token}"
    }
    response = requests.post(url, json=data, headers=headers)
    print(f"状态码: {response.status_code}")
    if response.status_code == 200:
        print(f"响应: {response.json()}")
    else:
        print(f"响应: {response.text}")
    return response.status_code == 200

def test_account_summary(token):
    """测试账户汇总接口"""
    print("\n测试账户汇总接口...")
    url = f"{BASE_URL}/api/account/summary"
    headers = {
        "Authorization": f"Bearer {token}"
    }
    response = requests.get(url, headers=headers)
    print(f"状态码: {response.status_code}")
    if response.status_code == 200:
        print(f"响应: {response.json()}")
    else:
        print(f"响应: {response.text}")
    return response.status_code == 200

def test_positions(token):
    """测试持仓接口"""
    print("\n测试持仓接口...")
    url = f"{BASE_URL}/api/positions"
    headers = {
        "Authorization": f"Bearer {token}"
    }
    response = requests.get(url, headers=headers)
    print(f"状态码: {response.status_code}")
    if response.status_code == 200:
        print(f"响应: {response.json()}")
    else:
        print(f"响应: {response.text}")
    return response.status_code == 200

def test_strategies(token):
    """测试策略列表接口"""
    print("\n测试策略列表接口...")
    url = f"{BASE_URL}/api/strategies"
    headers = {
        "Authorization": f"Bearer {token}"
    }
    response = requests.get(url, headers=headers)
    print(f"状态码: {response.status_code}")
    if response.status_code == 200:
        print(f"响应: {response.json()}")
    else:
        print(f"响应: {response.text}")
    return response.status_code == 200

if __name__ == "__main__":
    print("=" * 50)
    print("天行量化系统 API 测试")
    print("=" * 50)
    print(f"\n测试地址: {BASE_URL}")
    print("\n使用说明:")
    print("1. 设置环境变量 TEST_USERNAME 和 TEST_PASSWORD")
    print("2. 如需测试账户连接，设置 TEST_ACCOUNT_ID 和 TEST_ACCOUNT_PASSWORD")
    print("3. 可以设置 API_BASE_URL 修改测试地址")
    print("=" * 50)
    
    # 测试健康检查
    health_ok = test_health()
    
    # 测试登录
    token = test_login()
    
    if token:
        print(f"\n获取到token，开始测试其他接口...")
        account_connection_ok = test_account_connection(token)
        account_summary_ok = test_account_summary(token)
        positions_ok = test_positions(token)
        strategies_ok = test_strategies(token)
        
        print("\n" + "=" * 50)
        print("测试结果汇总")
        print("=" * 50)
        print(f"健康检查: {'✅ 成功' if health_ok else '❌ 失败'}")
        print(f"登录: {'✅ 成功' if token else '❌ 失败'}")
        print(f"账户连接: {'✅ 成功' if account_connection_ok else '❌ 失败'}")
        print(f"账户汇总: {'✅ 成功' if account_summary_ok else '❌ 失败'}")
        print(f"持仓查询: {'✅ 成功' if positions_ok else '❌ 失败'}")
        print(f"策略列表: {'✅ 成功' if strategies_ok else '❌ 失败'}")
    else:
        print("\n❌ 登录失败，跳过其他测试")
