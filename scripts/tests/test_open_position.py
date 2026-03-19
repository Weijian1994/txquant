import requests
import json

# 测试开仓功能
def test_open_position():
    url = "http://localhost:8000/execute_strategy"
    data = {
        "strategy_id": 1,
        "action": "open_position",
        "symbol": "SHFE.cu2402",
        "direction": "BUY",
        "volume": 1
    }
    
    response = requests.post(url, json=data)
    print(f"Response status code: {response.status_code}")
    print(f"Response content: {response.json()}")

if __name__ == "__main__":
    test_open_position()
