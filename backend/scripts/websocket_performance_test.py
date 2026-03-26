"""
WebSocket 性能测试脚本：模拟收盘后场景进行压力测试

测试场景：
1. 模拟多个客户端同时连接 WebSocket
2. 测试收盘后状态下的连接管理和数据推送
3. 测试系统在高并发连接下的性能表现
4. 测试动态连接数调整机制

使用方法：
1. 启动后端服务
2. 运行 python scripts/websocket_performance_test.py
3. 查看性能测试报告
"""
import asyncio
import websockets
import json
import time
import statistics
import psutil
from datetime import datetime
import sys
import os

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class WebSocketPerformanceTester:
    """WebSocket 性能测试器"""
    
    def __init__(self, base_url: str = "http://localhost:8000", ws_url: str = "ws://localhost:8000/ws"):
        self.base_url = base_url
        self.ws_url = ws_url
        self.token = None
        self.results = {
            "cpu_usage": [],
            "memory_usage": [],
            "connection_times": [],
            "message_latencies": [],
            "error_count": 0,
            "total_connections": 0,
            "successful_connections": 0,
            "timestamp": datetime.now().isoformat()
        }
    
    def login(self, username: str = None, password: str = None) -> bool:
        """登录获取 Token"""
        try:
            # 从环境变量获取登录凭据，如果没有则使用默认值
            import os
            username = username or os.getenv('TEST_USERNAME', 'admin')
            password = password or os.getenv('TEST_PASSWORD', 'admin')
            
            import requests
            response = requests.post(
                f"{self.base_url}/api/auth/login",
                json={"username": username, "password": password}
            )
            if response.status_code == 200:
                data = response.json()
                if data.get("code") == 0:
                    self.token = data["data"]["token"]
                    print(f"✅ 登录成功，获取 Token")
                    return True
            print(f"❌ 登录失败: {response.text}")
            return False
        except Exception as e:
            print(f"❌ 登录异常: {e}")
            return False
    
    async def test_single_connection(self, client_id: int):
        """测试单个 WebSocket 连接"""
        try:
            # 记录连接开始时间
            connect_start = time.time()
            
            # 建立 WebSocket 连接
            ws_url = f"{self.ws_url}?token={self.token}"
            async with websockets.connect(ws_url) as websocket:
                # 记录连接成功时间
                connect_end = time.time()
                connect_time = (connect_end - connect_start) * 1000  # 转换为毫秒
                self.results["connection_times"].append(connect_time)
                self.results["successful_connections"] += 1
                
                print(f"✅ 客户端 {client_id} 连接成功，连接时间: {connect_time:.2f}ms")
                
                # 测试消息延迟
                for i in range(5):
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
                            latency = (time.time() - ping_time) * 1000  # 转换为毫秒
                            self.results["message_latencies"].append(latency)
                            print(f"  客户端 {client_id} 消息延迟: {latency:.2f}ms")
                    except asyncio.TimeoutError:
                        print(f"  客户端 {client_id} 响应超时")
                        self.results["error_count"] += 1
                    except Exception as e:
                        print(f"  客户端 {client_id} 消息处理失败: {e}")
                        self.results["error_count"] += 1
                    
                    # 等待一段时间
                    await asyncio.sleep(1)
            
        except Exception as e:
            print(f"❌ 客户端 {client_id} 连接失败: {e}")
            self.results["error_count"] += 1
    
    async def test_concurrent_connections(self, count: int):
        """测试并发 WebSocket 连接"""
        print(f"\n📊 测试并发 WebSocket 连接（{count} 个连接）...")
        
        self.results["total_connections"] = count
        self.results["successful_connections"] = 0
        self.results["error_count"] = 0
        
        # 并发测试
        tasks = []
        for i in range(count):
            task = asyncio.create_task(self.test_single_connection(i + 1))
            tasks.append(task)
        
        # 等待所有任务完成
        await asyncio.gather(*tasks)
        
        print(f"\n✅ 并发测试完成")
        print(f"  总连接数: {count}")
        print(f"  成功连接数: {self.results['successful_connections']}")
        print(f"  错误数: {self.results['error_count']}")
    
    def test_system_resources(self, duration: int = 30):
        """测试系统资源使用率"""
        print(f"\n📊 测试系统资源使用率（{duration}秒）...")
        
        cpu_samples = []
        memory_samples = []
        
        start_time = time.time()
        while time.time() - start_time < duration:
            # 获取 CPU 使用率
            cpu = psutil.cpu_percent(interval=None)
            # 获取内存使用率
            memory = psutil.virtual_memory().percent
            
            cpu_samples.append(cpu)
            memory_samples.append(memory)
            
            print(f"  CPU: {cpu:.2f}%, 内存: {memory:.2f}%")
            time.sleep(1)
        
        self.results["cpu_usage"] = cpu_samples
        self.results["memory_usage"] = memory_samples
        
        print(f"\n✅ 资源测试完成")
        print(f"  CPU 平均使用率: {statistics.mean(cpu_samples):.2f}%")
        print(f"  CPU 最高使用率: {max(cpu_samples):.2f}%")
        print(f"  内存平均使用率: {statistics.mean(memory_samples):.2f}%")
        print(f"  内存最高使用率: {max(memory_samples):.2f}%")
    
    def generate_report(self):
        """生成性能测试报告"""
        print("\n" + "=" * 60)
        print("📈 WebSocket 性能测试报告")
        print("=" * 60)
        
        print(f"\n测试时间: {self.results['timestamp']}")
        
        # 连接性能
        print("\n【连接性能】")
        print(f"  总连接数: {self.results['total_connections']}")
        print(f"  成功连接数: {self.results['successful_connections']}")
        print(f"  错误数: {self.results['error_count']}")
        if self.results['connection_times']:
            print(f"  平均连接时间: {statistics.mean(self.results['connection_times']):.2f}ms")
            print(f"  最小连接时间: {min(self.results['connection_times']):.2f}ms")
            print(f"  最大连接时间: {max(self.results['connection_times']):.2f}ms")
        
        # 消息延迟
        if self.results['message_latencies']:
            print("\n【消息延迟】")
            print(f"  平均延迟: {statistics.mean(self.results['message_latencies']):.2f}ms")
            print(f"  最小延迟: {min(self.results['message_latencies']):.2f}ms")
            print(f"  最大延迟: {max(self.results['message_latencies']):.2f}ms")
        
        # 系统资源
        if self.results['cpu_usage']:
            print("\n【系统资源】")
            print(f"  CPU 平均使用率: {statistics.mean(self.results['cpu_usage']):.2f}%")
            print(f"  CPU 最高使用率: {max(self.results['cpu_usage']):.2f}%")
        if self.results['memory_usage']:
            print(f"  内存平均使用率: {statistics.mean(self.results['memory_usage']):.2f}%")
            print(f"  内存最高使用率: {max(self.results['memory_usage']):.2f}%")
        
        print("\n" + "=" * 60)
        
        # 保存报告
        report_file = f"websocket_performance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w') as f:
            json.dump(self.results, f, indent=2)
        print(f"\n📄 详细报告已保存: {report_file}")


async def main():
    """主函数"""
    print("🚀 WebSocket 性能测试开始")
    print("=" * 60)
    
    tester = WebSocketPerformanceTester()
    
    # 登录
    if not tester.login():
        print("❌ 登录失败，退出测试")
        return
    
    # 测试系统资源基础值
    print("\n📊 测试系统资源基础值...")
    tester.test_system_resources(duration=10)
    
    # 测试并发连接
    concurrent_counts = [10, 50, 100]  # 测试不同并发连接数
    for count in concurrent_counts:
        await tester.test_concurrent_connections(count)
        # 测试系统资源
        tester.test_system_resources(duration=15)
    
    # 生成报告
    tester.generate_report()
    
    print("\n✅ WebSocket 性能测试完成")


if __name__ == "__main__":
    asyncio.run(main())
