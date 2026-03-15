"""
测试API接口
"""
import requests
import json

BASE_URL = "http://localhost:8001"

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
        "username": "alex",
        "password": "123456"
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
    data = {
        "account_id": "18978963066",
        "password": "Aimbobox00!?"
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
    """测试账户摘要接口"""
    print("\n测试账户摘要接口...")
    url = f"{BASE_URL}/api/account/summary"
    headers = {
        "Authorization": f"Bearer {token}"
    }
    response = requests.get(url, headers=headers)
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.json()}")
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
    print(f"响应: {response.json()}")
    return response.status_code == 200

def test_strategies(token):
    """测试策略接口"""
    print("\n测试策略接口...")
    url = f"{BASE_URL}/api/strategies"
    headers = {
        "Authorization": f"Bearer {token}"
    }
    response = requests.get(url, headers=headers)
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.json()}")
    return response.status_code == 200

def main():
    """主测试函数"""
    print("开始测试API接口...")
    
    # 测试健康检查
    health_ok = test_health()
    
    # 测试登录
    token = test_login()
    
    if token:
        # 测试其他接口
        account_connection_ok = test_account_connection(token)
        account_summary_ok = test_account_summary(token)
        positions_ok = test_positions(token)
        strategies_ok = test_strategies(token)
        
        print("\n测试结果汇总:")
        print(f"健康检查: {'✅ 成功' if health_ok else '❌ 失败'}")
        print(f"登录: {'✅ 成功' if token else '❌ 失败'}")
        print(f"账户连接: {'✅ 成功' if account_connection_ok else '❌ 失败'}")
        print(f"账户摘要: {'✅ 成功' if account_summary_ok else '❌ 失败'}")
        print(f"持仓接口: {'✅ 成功' if positions_ok else '❌ 失败'}")
        print(f"策略接口: {'✅ 成功' if strategies_ok else '❌ 失败'}")
    else:
        print("❌ 登录失败，无法测试其他接口")

if __name__ == "__main__":
    main()
