"""
测试完整的URL路径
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
    
    # 测试完整的策略接口路径
    print("\n测试策略接口...")
    headers = {"Authorization": f"Bearer {token}"}
    # 测试不同的URL格式
    test_urls = [
        "http://localhost:8001/api/strategies",
        "http://localhost:8001/api/account/summary",
        "http://localhost:8001/api/positions",
        "http://localhost:8001/api/auth/status"
    ]
    
    for url in test_urls:
        print(f"\n测试: {url}")
        response = requests.get(url, headers=headers)
        print(f"状态码: {response.status_code}")
        print(f"响应: {response.text}")
