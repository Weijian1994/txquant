import requests
import json

print("=" * 60)
print("API 功能验证")
print("=" * 60)

BASE_URL = "http://localhost:8000"

def test_endpoint(method, url, description):
    try:
        print(f"\n▶️ 测试: {description}")
        print(f"   URL: {method} {url}")
        
        if method == "GET":
            response = requests.get(url, timeout=10)
        elif method == "POST":
            response = requests.post(url, timeout=10)
        
        print(f"   状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"   响应: {json.dumps(data, ensure_ascii=False, indent=2)[:500]}")
            return True
        else:
            print(f"   错误: {response.text}")
            return False
    except Exception as e:
        print(f"   ❌ 异常: {str(e)}")
        return False

print("\n1. 健康检查")
test_endpoint("GET", f"{BASE_URL}/api/monitor/health", "健康检查接口")

print("\n2. 系统监控指标")
test_endpoint("GET", f"{BASE_URL}/api/monitor/metrics", "监控指标接口")

print("\n3. 价格服务状态")
test_endpoint("GET", f"{BASE_URL}/api/monitor/price-service", "价格服务状态接口")

print("\n4. WebSocket 连接统计")
test_endpoint("GET", f"{BASE_URL}/api/monitor/websocket", "WebSocket 连接统计")

print("\n5. API 文档")
print(f"   访问: {BASE_URL}/docs")

print("\n" + "=" * 60)
print("验证完成")
print("=" * 60)
