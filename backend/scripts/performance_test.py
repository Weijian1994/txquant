"""
性能测试脚本：对比优化前后的性能指标

测试指标：
1. CPU 使用率
2. 内存使用率
3. 数据库响应时间
4. WebSocket 推送延迟

使用方法：
1. 启动后端服务
2. 运行 python scripts/performance_test.py
3. 查看性能报告
"""
import time
import psutil
import requests
import asyncio
import websockets
import json
import statistics
from datetime import datetime
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class PerformanceTester:
    """性能测试器"""
    
    def __init__(self, base_url: str = "http://localhost:8000", ws_url: str = "ws://localhost:8000/ws"):
        self.base_url = base_url
        self.ws_url = ws_url
        self.token = None
        self.results = {
            "cpu_usage": [],
            "memory_usage": [],
            "api_response_time": [],
            "ws_latency": [],
            "timestamp": datetime.now().isoformat()
        }
        
    def login(self, username: str, password: str) -> bool:
        """登录获取 Token"""
        try:
            response = requests.post(
                f"{self.base_url}/api/auth/login",
                json={"username": username, "password": password}
            )
            if response.status_code == 200:
                data = response.json()
                if data.get("code") == 0:
                    self.token = data["data"]["token"]
                    print("OK 登录成功，获取 Token")
                    return True
            print(f"ERR 登录失败: {response.text}")
            return False
        except Exception as e:
            print(f"ERR 登录异常: {e}")
            return False
    
    def test_cpu_memory(self, duration: int = 60):
        """测试 CPU 和内存使用率"""
        print(f"\n测试 CPU 和内存使用率（{duration}秒）...")
        
        cpu_samples = []
        memory_samples = []
        
        start_time = time.time()
        while time.time() - start_time < duration:
            # 获取 CPU 使用率（非阻塞）
            cpu = psutil.cpu_percent(interval=None)
            # 获取内存使用率
            memory = psutil.virtual_memory().percent
            
            cpu_samples.append(cpu)
            memory_samples.append(memory)
            
            time.sleep(1)
        
        self.results["cpu_usage"] = cpu_samples
        self.results["memory_usage"] = memory_samples
        
        print(f"OK CPU 平均使用率: {statistics.mean(cpu_samples):.2f}%")
        print(f"OK CPU 最高使用率: {max(cpu_samples):.2f}%")
        print(f"OK 内存平均使用率: {statistics.mean(memory_samples):.2f}%")
        print(f"OK 内存最高使用率: {max(memory_samples):.2f}%")
    
    def test_api_response_time(self, iterations: int = 100):
        """测试 API 响应时间"""
        print(f"\n测试 API 响应时间（{iterations}次请求）...")
        
        if not self.token:
            print("ERR 未登录，跳过 API 测试")
            return
        
        headers = {"Authorization": f"Bearer {self.token}"}
        response_times = []
        
        endpoints = [
            "/api/positions",
            "/api/account/summary",
            "/api/strategies",
        ]
        
        for i in range(iterations):
            endpoint = endpoints[i % len(endpoints)]
            try:
                start = time.time()
                response = requests.get(
                    f"{self.base_url}{endpoint}",
                    headers=headers,
                    timeout=10
                )
                elapsed = (time.time() - start) * 1000  # 转换为毫秒
                response_times.append(elapsed)
                
                if i % 20 == 0:
                    print(f"  进度: {i}/{iterations}, 当前响应时间: {elapsed:.2f}ms")
                    
            except Exception as e:
                print(f"  请求失败: {e}")
        
        self.results["api_response_time"] = response_times
        
        if response_times:
            print(f"OK 平均响应时间: {statistics.mean(response_times):.2f}ms")
            print(f"OK 最小响应时间: {min(response_times):.2f}ms")
            print(f"OK 最大响应时间: {max(response_times):.2f}ms")
            print(f"OK 95% 分位响应时间: {statistics.quantiles(response_times, n=20)[18]:.2f}ms")
    
    async def test_websocket_latency(self, duration: int = 30):
        """测试 WebSocket 延迟"""
        print(f"\n测试 WebSocket 延迟（{duration}秒）...")
        
        if not self.token:
            print("ERR 未登录，跳过 WebSocket 测试")
            return
        
        latencies = []
        
        try:
            ws_url = f"{self.ws_url}?token={self.token}"
            async with websockets.connect(ws_url) as websocket:
                start_time = time.time()
                
                while time.time() - start_time < duration:
                    # 发送 ping
                    ping_time = time.time()
                    await websocket.send(json.dumps({"type": "ping"}))
                    
                    # 等待 pong
                    try:
                        response = await asyncio.wait_for(
                            websocket.recv(),
                            timeout=5
                        )
                        data = json.loads(response)
                        if data.get("type") == "pong":
                            latency = (time.time() - ping_time) * 1000
                            latencies.append(latency)
                    except asyncio.TimeoutError:
                        print("  WebSocket 响应超时")
                    
                    await asyncio.sleep(1)
        
        except Exception as e:
            print(f"ERR WebSocket 测试失败: {e}")
        
        self.results["ws_latency"] = latencies
        
        if latencies:
            print(f"OK 平均延迟: {statistics.mean(latencies):.2f}ms")
            print(f"OK 最小延迟: {min(latencies):.2f}ms")
            print(f"OK 最大延迟: {max(latencies):.2f}ms")
    
    def generate_report(self):
        """生成性能报告"""
        print("\n" + "=" * 60)
        print("性能测试报告")
        print("=" * 60)
        
        print(f"\n测试时间: {self.results['timestamp']}")
        
        # CPU 和内存
        if self.results["cpu_usage"]:
            print("\n【CPU 使用率】")
            print(f"  平均值: {statistics.mean(self.results['cpu_usage']):.2f}%")
            print(f"  最大值: {max(self.results['cpu_usage']):.2f}%")
            print(f"  最小值: {min(self.results['cpu_usage']):.2f}%")
        
        if self.results["memory_usage"]:
            print("\n【内存使用率】")
            print(f"  平均值: {statistics.mean(self.results['memory_usage']):.2f}%")
            print(f"  最大值: {max(self.results['memory_usage']):.2f}%")
            print(f"  最小值: {min(self.results['memory_usage']):.2f}%")
        
        # API 响应时间
        if self.results["api_response_time"]:
            print("\n【API 响应时间】")
            print(f"  平均值: {statistics.mean(self.results['api_response_time']):.2f}ms")
            print(f"  最小值: {min(self.results['api_response_time']):.2f}ms")
            print(f"  最大值: {max(self.results['api_response_time']):.2f}ms")
            print(f"  95% 分位: {statistics.quantiles(self.results['api_response_time'], n=20)[18]:.2f}ms")
        
        # WebSocket 延迟
        if self.results["ws_latency"]:
            print("\n【WebSocket 延迟】")
            print(f"  平均值: {statistics.mean(self.results['ws_latency']):.2f}ms")
            print(f"  最小值: {min(self.results['ws_latency']):.2f}ms")
            print(f"  最大值: {max(self.results['ws_latency']):.2f}ms")
        
        print("\n" + "=" * 60)
        
        # 保存报告
        report_file = f"performance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w') as f:
            json.dump(self.results, f, indent=2)
        print(f"\n详细报告已保存: {report_file}")


async def main():
    """主函数"""
    print("Performance test start")
    print("=" * 60)
    
    tester = PerformanceTester()
    
    # 测试 CPU 和内存
    tester.test_cpu_memory(duration=int(os.environ.get("PERF_CPU_SECONDS", "10")))

    username = os.environ.get("PERF_TEST_USER")
    password = os.environ.get("PERF_TEST_PASS")
    if username and password:
        if tester.login(username=username, password=password):
            tester.test_api_response_time(iterations=int(os.environ.get("PERF_API_ITERS", "30")))
            try:
                await tester.test_websocket_latency(duration=int(os.environ.get("PERF_WS_SECONDS", "10")))
            except Exception as e:
                print(f"ERR WebSocket 测试异常: {e}")
    else:
        print("PERF_TEST_USER/PERF_TEST_PASS not set; skip API/WebSocket tests")
    
    # 生成报告
    tester.generate_report()
    
    print("\nPerformance test done")


if __name__ == "__main__":
    asyncio.run(main())
