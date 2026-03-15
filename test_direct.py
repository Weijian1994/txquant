"""
直接测试API接口
"""
import requests

# 测试健康检查
print("测试健康检查...")
response = requests.get("http://localhost:8001/health")
print(f"健康检查 - 状态码: {response.status_code}")
print(f"健康检查 - 响应: {response.json()}")

# 测试登录
print("\n测试登录...")
login_data = {
    "username": "alex",
    "password": "123456"
}
login_response = requests.post("http://localhost:8001/api/auth/login", json=login_data)
print(f"登录 - 状态码: {login_response.status_code}")
print(f"登录 - 响应: {login_response.json()}")

if login_response.status_code == 200:
    token = login_response.json().get('data', {}).get('token')
    print(f"\n获取到token: {token}")
    
    # 测试策略接口
    print("\n测试策略接口...")
    headers = {"Authorization": f"Bearer {token}"}
    strategies_response = requests.get("http://localhost:8001/api/strategies", headers=headers)
    print(f"策略接口 - 状态码: {strategies_response.status_code}")
    print(f"策略接口 - 响应: {strategies_response.text}")
