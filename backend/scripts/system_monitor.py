"""
系统监控脚本 - 定期检查系统各组件状态并发送告警
"""
import os
import sys
import time
import json
import logging
from datetime import datetime

# 添加项目根目录到Python路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.alert import AlertManager
from app.core.monitor import SystemMonitor
from app.db import SessionLocal

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('system_monitor.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('system_monitor')

class MonitorService:
    def __init__(self):
        from app.config import settings
        self.alert_manager = AlertManager()
        # 尝试导入notifier并传入
        try:
            from app.core.alert import notifier
            self.system_monitor = SystemMonitor(notifier=notifier)
        except ImportError as e:
            # 如果无法导入notifier，创建无notifier的实例
            logger.warning(f"无法导入告警通知器，告警将无法发送: {e}")
            self.system_monitor = SystemMonitor()
        self.check_interval = settings.monitor_interval  # 检查间隔（秒）
        self.alert_cooling_period = settings.alert_cooldown  # 告警冷却期（秒）
        self.last_alert_time = {}
    
    def check_redis(self):
        """检查 Redis 状态"""
        try:
            from app.core.cache import cache
            cache.init()
            if cache.redis:
                cache.redis.ping()
                return True, "Redis 连接正常"
            else:
                return False, "Redis 未连接（使用内存缓存）"
        except Exception as e:
            return False, f"Redis 连接失败: {e}"
    
    def check_database(self):
        """检查数据库状态"""
        try:
            from sqlalchemy import text
            db = SessionLocal()
            db.execute(text("SELECT 1"))
            db.close()
            return True, "数据库连接正常"
        except Exception as e:
            return False, f"数据库连接失败: {e}"
    
    def check_api(self):
        """检查 API 状态"""
        try:
            import requests
            response = requests.get("http://localhost:8000/health", timeout=5)
            if response.status_code == 200:
                return True, f"API 服务正常 (状态码: {response.status_code})"
            else:
                return False, f"API 服务异常 (状态码: {response.status_code})"
        except requests.exceptions.ConnectionError:
            return False, "API 服务未启动"
        except Exception as e:
            return False, f"API 检查失败: {e}"
    
    def check_price_service(self):
        """检查价格服务状态"""
        try:
            from app.services.price_service_v2 import get_price_service_v2
            ps = get_price_service_v2()
            status = "运行中" if ps.is_running else "已停止"
            symbols = len(ps.subscribed_symbols)
            return True, f"价格服务: {status}, 订阅合约: {symbols}"
        except Exception as e:
            return False, f"价格服务检查失败: {e}"
    
    def check_system_resources(self):
        """检查系统资源使用情况"""
        try:
            import psutil
            cpu_percent = psutil.cpu_percent()
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')
            
            return True, {
                "cpu_percent": cpu_percent,
                "memory_percent": memory.percent,
                "disk_percent": disk.percent
            }
        except Exception as e:
            return False, f"系统资源检查失败: {e}"
    
    def run_checks(self):
        """运行所有检查"""
        checks = [
            ("Redis", self.check_redis),
            ("数据库", self.check_database),
            ("API 服务", self.check_api),
            ("价格服务", self.check_price_service),
            ("系统资源", self.check_system_resources),
        ]
        
        results = {}
        all_passed = True
        
        for name, check_func in checks:
            try:
                success, message = check_func()
                results[name] = {
                    "success": success,
                    "message": message
                }
                if not success:
                    all_passed = False
                    # 发送告警
                    self.send_alert(name, message)
            except Exception as e:
                results[name] = {
                    "success": False,
                    "message": f"检查异常: {e}"
                }
                all_passed = False
                # 发送告警
                self.send_alert(name, f"检查异常: {e}")
        
        return all_passed, results
    
    def send_alert(self, service_name, message):
        """发送告警通知"""
        alert_key = f"{service_name}_alert"
        current_time = time.time()
        
        # 检查冷却期
        if alert_key in self.last_alert_time:
            if current_time - self.last_alert_time[alert_key] < self.alert_cooling_period:
                logger.info(f"告警冷却中，跳过发送: {service_name}")
                return
        
        # 发送告警
        try:
            self.alert_manager.send_alert(
                title=f"系统监控告警: {service_name}",
                content=f"服务状态异常: {message}",
                level="error"
            )
            self.last_alert_time[alert_key] = current_time
            logger.info(f"已发送告警: {service_name}")
        except Exception as e:
            logger.error(f"发送告警失败: {e}")
    
    def run(self):
        """运行监控服务"""
        logger.info("系统监控服务启动")
        
        try:
            while True:
                logger.info("开始系统状态检查")
                all_passed, results = self.run_checks()
                
                # 记录检查结果
                status = "正常" if all_passed else "异常"
                logger.info(f"系统状态: {status}")
                logger.info(f"检查结果: {json.dumps(results, ensure_ascii=False, indent=2)}")
                
                # 等待下一次检查
                time.sleep(self.check_interval)
        except KeyboardInterrupt:
            logger.info("系统监控服务停止")
        except Exception as e:
            logger.error(f"监控服务异常: {e}")

if __name__ == "__main__":
    monitor = MonitorService()
    monitor.run()
