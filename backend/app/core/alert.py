"""
告警通知模块 - 支持钉钉/企业微信通知
"""
import requests
import logging
import random
import time
from datetime import datetime
from typing import Optional
from app.config import settings

logger = logging.getLogger(__name__)


class AlertNotifier:
    """告警通知器"""
    
    def __init__(self):
        self._last_alert_time = {}
        # 安全读取配置，处理可能的配置缺失或类型错误
        cooldown = getattr(settings, 'alert_cooldown', None)
        if not isinstance(cooldown, int) or cooldown <= 0:
            logger.warning(f"Invalid alert cooldown config: {cooldown}, fallback to 180s")
            cooldown = 180
        self._alert_cooldown = cooldown  # 从配置文件读取冷却时间，默认3分钟
    
    def _should_alert(self, alert_type: str) -> bool:
        """检查是否应该发送告警（避免频繁告警）"""
        current_time = time.time()
        last_time = self._last_alert_time.get(alert_type, 0)
        
        if current_time - last_time > self._alert_cooldown:
            self._last_alert_time[alert_type] = current_time
            return True
        return False
    
    def send_dingtalk(self, webhook: str, title: str, content: str) -> bool:
        """发送钉钉通知"""
        if not webhook:
            return False
        
        try:
            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "title": title,
                    "text": content
                }
            }
            response = requests.post(webhook, json=payload, timeout=5)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"DingTalk notify failed: {e}")
            return False
    
    def send_wecom(self, webhook: str, title: str, content: str) -> bool:
        """发送企业微信通知"""
        if not webhook:
            return False
        
        try:
            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "content": f"### {title}\n\n{content}"
                }
            }
            response = requests.post(webhook, json=payload, timeout=5)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"WeCom notify failed: {e}")
            return False
    
    def send_feishu(self, webhook: str, title: str, content: str) -> bool:
        """发送飞书通知"""
        
        
        if not webhook:
            return False
        
        headers = {
            "Content-Type": "application/json"
        }
        
        payload = {
            "msg_type": "markdown",
            "content": {
                "markdown": f"# {title}\n\n{content}"
            }
        }
        
        max_retries = 3
        for retry in range(max_retries):
            try:
                response = requests.post(
                    webhook, 
                    json=payload, 
                    headers=headers, 
                    timeout=5
                )
                if response.status_code == 200:
                    return True
                logger.warning(f"Feishu notify failed, status: {response.status_code}, retry: {retry+1}/{max_retries}")
            except requests.exceptions.Timeout:
                logger.warning(f"Feishu notify timeout, retry: {retry+1}/{max_retries}")
            except requests.exceptions.ConnectionError:
                logger.error(f"Feishu notify connection error, retry: {retry+1}/{max_retries}")
            except requests.exceptions.SSLError:
                logger.error(f"Feishu notify SSL error, retry: {retry+1}/{max_retries}")
            except requests.exceptions.RequestException as e:
                logger.error(f"Feishu notify request error: {e}, retry: {retry+1}/{max_retries}")
            except Exception as e:
                logger.error(f"Feishu notify unknown error: {e}, retry: {retry+1}/{max_retries}")
            
            if retry < max_retries - 1:
                # 使用指数退避策略，添加随机化避免请求风暴
                sleep_time = min(2 ** retry + random.uniform(0.5, 2.0), 10)  # 最大不超过10秒
                logger.info(f"Retry in {sleep_time:.2f}s")
                time.sleep(sleep_time)
        
        return False
    
    def alert_redis_down(self):
        """Redis 连接失败告警"""
        if not self._should_alert("redis_down"):
            return
        
        title = "系统通知：Redis 连接失败"
        content = f"""**天行量化交易系统**

**通知类型**: 系统告警
**时间**: {self._get_current_time()}
**内容**: Redis 连接失败，系统已自动降级到内存缓存
**影响**: 多进程部署时数据可能暂时不一致

**建议操作**:
1. 检查 Redis 服务是否正常运行
2. 确认 Redis 配置是否正确
3. 若问题持续，请重启 Redis 服务

**服务状态**: 系统仍可正常运行，部分功能可能受限
"""
        
        self._send_alert(title, content, "error")
    
    def alert_redis_recovered(self):
        """Redis 恢复通知"""
        title = "系统通知：Redis 连接已恢复"
        content = f"""**天行量化交易系统**

**通知类型**: 系统恢复
**时间**: {self._get_current_time()}
**内容**: Redis 连接已成功恢复
**状态**: 系统已切换回 Redis 缓存，所有功能恢复正常

**服务状态**: 系统运行正常
"""
        
        self._send_alert(title, content, "info")
    
    def alert_database_down(self):
        """数据库连接失败告警"""
        if not self._should_alert("database_down"):
            return
        
        title = "系统通知：数据库连接失败"
        content = f"""**天行量化交易系统**

**通知类型**: 系统告警
**时间**: {self._get_current_time()}
**内容**: 数据库连接失败，系统可能无法正常运行
**影响**: 无法读写数据，交易功能可能完全不可用

**建议操作**:
1. 检查数据库服务是否正常运行
2. 确认数据库配置是否正确
3. 若问题持续，请重启数据库服务
4. 检查网络连接是否正常

**服务状态**: 系统可能完全不可用
"""
        
        self._send_alert(title, content, "error")
    
    def alert_database_recovered(self):
        """数据库恢复通知"""
        title = "系统通知：数据库连接已恢复"
        content = f"""**天行量化交易系统**

**通知类型**: 系统恢复
**时间**: {self._get_current_time()}
**内容**: 数据库连接已成功恢复
**状态**: 系统所有功能已恢复正常

**服务状态**: 系统运行正常
"""
        
        self._send_alert(title, content, "info")
    
    def alert_trade_failed(self, symbol: str, error: str):
        """交易执行失败告警"""
        if not self._should_alert(f"trade_failed_{symbol}"):
            return
        
        title = f"交易执行失败：{symbol}"
        content = f"""**天行量化交易系统**

**通知类型**: 交易告警
**时间**: {self._get_current_time()}
**内容**: 交易执行失败
**品种**: {symbol}
**错误信息**: {error}
**影响**: 交易指令未执行，可能影响策略运行

**建议操作**:
1. 检查交易品种是否可交易
2. 确认账户资金是否充足
3. 检查网络连接是否正常
4. 查看交易日志获取详细错误信息

**服务状态**: 其他交易可能仍可正常执行
"""
        
        self._send_alert(title, content, "error")
    
    def alert_cpu_high(self, usage: float):
        """CPU使用率过高告警"""
        if not self._should_alert("cpu_high"):
            return
        
        title = "系统通知：CPU使用率过高"
        content = f"""**天行量化交易系统**

**通知类型**: 系统告警
**时间**: {self._get_current_time()}
**内容**: CPU使用率过高
**当前使用率**: {usage:.1f}%
**影响**: 系统响应可能变慢，交易执行可能延迟

**建议操作**:
1. 检查是否有异常进程占用CPU
2. 考虑升级服务器配置
3. 优化策略代码，减少CPU密集型操作
4. 关闭不必要的服务

**服务状态**: 系统仍可运行，但性能下降
"""
        
        self._send_alert(title, content, "warning")
    
    def alert_memory_high(self, usage: float):
        """内存使用率过高告警"""
        if not self._should_alert("memory_high"):
            return
        
        # 获取内存使用趋势
        memory_trend = []
        try:
            from app.core.cache import cache
            if cache:
                memory_trend = cache.get("monitor:memory_trend") or []
        except Exception:
            pass
        
        # 构建趋势信息
        trend_info = ""
        if memory_trend:
            trend_info = "\n**内存使用趋势**: "
            for i, point in enumerate(memory_trend[-5:], 1):
                trend_info += f"{point['usage']:.1f}% "
        
        title = "系统通知：内存使用率过高"
        content = f"""**天行量化交易系统**

**通知类型**: 系统告警
**时间**: {self._get_current_time()}
**内容**: 内存使用率过高
**当前使用率**: {usage:.1f}%
{trend_info}
**影响**: 系统可能出现内存不足，导致服务崩溃

**建议操作**:
1. 检查是否有内存泄漏
2. 考虑增加服务器内存
3. 优化代码，减少内存占用
4. 清理临时文件和缓存
5. 检查是否有异常进程占用过多内存

**服务状态**: 系统可能不稳定，有崩溃风险
"""
        
        self._send_alert(title, content, "warning")
    
    def alert_disk_high(self, usage: float):
        """磁盘使用率过高告警"""
        if not self._should_alert("disk_high"):
            return
        
        title = "系统通知：磁盘使用率过高"
        content = f"""**天行量化交易系统**

**通知类型**: 系统告警
**时间**: {self._get_current_time()}
**内容**: 磁盘使用率过高
**当前使用率**: {usage:.1f}%
**影响**: 系统可能无法写入数据，交易记录可能丢失

**建议操作**:
1. 清理不必要的文件
2. 考虑扩展磁盘空间
3. 检查是否有日志文件过大
4. 定期备份数据

**服务状态**: 系统仍可运行，但有数据丢失风险
"""
        
        self._send_alert(title, content, "warning")
    
    def alert_deployment_start(self, version: str):
        """部署开始通知"""
        title = "系统通知：部署开始"
        content = f"""**天行量化交易系统**

**通知类型**: 部署通知
**时间**: {self._get_current_time()}
**内容**: 系统开始部署
**部署版本**: {version}

**影响**: 部署过程中系统可能暂时不可用

**建议操作**:
1. 等待部署完成
2. 部署完成后检查系统功能
3. 如有问题，请联系技术支持

**服务状态**: 系统正在部署中
"""
        
        self._send_alert(title, content, "info")
    
    def alert_deployment_success(self, version: str, duration: float):
        """部署成功通知"""
        title = "系统通知：部署成功"
        content = f"""**天行量化交易系统**

**通知类型**: 部署通知
**时间**: {self._get_current_time()}
**内容**: 系统部署成功
**部署版本**: {version}
**部署耗时**: {duration:.2f}秒

**影响**: 系统已更新到最新版本

**建议操作**:
1. 登录系统检查功能是否正常
2. 验证交易策略是否正常运行
3. 确认数据是否完整

**服务状态**: 系统运行正常
"""
        
        self._send_alert(title, content, "info")
    
    def alert_deployment_failure(self, version: str, error: str):
        """部署失败通知"""
        title = "系统通知：部署失败"
        content = f"""**天行量化交易系统**

**通知类型**: 部署通知
**时间**: {self._get_current_time()}
**内容**: 系统部署失败
**部署版本**: {version}
**错误信息**: {error}

**影响**: 系统仍使用旧版本，新功能无法使用

**建议操作**:
1. 查看部署日志获取详细错误信息
2. 解决错误后重新部署
3. 如问题持续，请联系技术支持

**服务状态**: 系统仍可运行（旧版本）
"""
        
        self._send_alert(title, content, "error")
    
    def send_alert(self, title: str, message: str, level: str = "info") -> bool:
        """对外提供的发送告警接口 (带冷却机制)"""
        # 使用 title 作为告警类型的标识
        if not self._should_alert(title):
            return False
        return self._send_alert(title, message, level)
    
    def _send_alert(self, title: str, content: str, level: str = "info") -> bool:
        """发送告警"""
        webhook_url = getattr(settings, 'alert_webhook_url', None)
        alert_type = getattr(settings, 'alert_type', 'dingtalk')
        
        if not webhook_url:
            logger.warning(f"未配置告警 Webhook，跳过告警: {title}")
            return False
        
        # 添加严重级别标记
        level_emoji = {
            "error": "🔴",
            "warning": "⚠️",
            "info": "ℹ️"
        }.get(level, "⚠️")
        
        titled_with_level = f"{level_emoji} {title}"
        
        if alert_type == 'dingtalk':
            return self.send_dingtalk(webhook_url, titled_with_level, content)
        elif alert_type == 'wecom':
            return self.send_wecom(webhook_url, titled_with_level, content)
        elif alert_type == 'feishu':
            return self.send_feishu(webhook_url, titled_with_level, content)
        else:
            logger.warning(f"未知的告警类型: {alert_type}")
            return False
    
    def _get_current_time(self) -> str:
        """获取当前时间字符串"""
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


notifier = AlertNotifier()
