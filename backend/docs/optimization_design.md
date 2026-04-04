# 交易系统后端逻辑优化设计方案

## 一、设计目标

1. **消除硬编码**：将所有硬编码的参数移到配置文件或数据库中
2. **修复逻辑错误**：修复熔断机制、重连逻辑等核心逻辑错误
3. **提高可配置性**：使系统能够根据不同的运行环境进行调整
4. **增强可维护性**：提取公共逻辑，减少代码重复

## 二、配置文件扩展设计

### 2.1 新增配置项

在 `backend/app/config.py` 中新增以下配置项：

```python
class Settings(BaseSettings):
    # ... 现有配置项 ...
    
    # ========== 交易引擎配置 ==========
    # 交易频率限制
    max_trades_per_second: int = 5  # 每秒最大交易次数
    max_trades_per_day: int = 1000  # 每日最大交易次数
    # 夜盘交易仓位限制
    night_position_limit: int = 10  # 夜盘最大持仓手数
    
    # ========== 风险管理配置 ==========
    # 熔断机制阈值（按顺序检查）
    circuit_breaker_thresholds: list[float] = [0.05, 0.07]  # 5%, 7%
    # 市场集中度风险
    market_concentration_threshold: float = 0.1  # 单品种持仓不超过市场总持仓的10%
    # 连续亏损风控
    max_consecutive_loss_days: int = 3  # 连续亏损天数阈值
    consecutive_loss_limit_ratio: float = 0.5  # 连续亏损后仓位限制比例
    
    # ========== 账户管理配置 ==========
    default_initial_balance: float = 100000.0  # 默认初始资金
    
    # ========== 价格服务配置 ==========
    # 数据库同步频率
    trading_hours_sync_interval: float = 1.0  # 交易时间内同步间隔（秒）
    market_closed_sync_interval: float = 30.0  # 收盘后同步间隔（秒）
    # 价格缓存过期时间
    trading_hours_price_expire: int = 10  # 交易时间内价格缓存过期时间（秒）
    market_closed_price_expire: int = 300  # 收盘后价格缓存过期时间（秒）
    
    # ========== 缓存配置 ==========
    max_memory_cache_size: int = 5000  # 最大内存缓存条目数
    cache_retry_interval: int = 60  # 缓存重试间隔（秒）
    redis_connect_timeout: int = 5  # Redis连接超时（秒）
    redis_socket_timeout: int = 5  # Redis读写超时（秒）
    
    # ========== 监控配置 ==========
    monitor_interval: int = 60  # 监控间隔（秒）
    alert_retention_days: int = 1  # 告警保留天数
    max_alert_count: int = 100  # 最大告警数量
    # 告警阈值
    alert_cpu_usage: float = 80.0  # CPU使用率告警阈值
    alert_memory_usage: float = 80.0  # 内存使用率告警阈值
    alert_disk_usage: float = 80.0  # 磁盘使用率告警阈值
    alert_api_error_rate: float = 0.1  # API错误率告警阈值
    alert_api_response_time: int = 1000  # API响应时间告警阈值（毫秒）
    
    # ========== 定时任务配置 ==========
    log_retention_days: int = 365  # 日志保留天数（改为1年）
    backup_hour: int = 2  # 备份执行时间（小时）
    cleanup_hour: int = 3  # 清理执行时间（小时）
    verify_hour: int = 4  # 验证执行时间（小时）
    
    # ========== WebSocket监控配置 ==========
    max_ws_history: int = 1000  # WebSocket最大历史记录数
    max_message_times: int = 100  # 最大消息处理时间记录数
    max_resource_metrics: int = 100  # 最大资源指标记录数
    max_connection_history_return: int = 50  # 返回的连接历史记录数
    
    # ========== 依赖注入配置 ==========
    user_exists_cache_expire: int = 600  # 用户存在缓存过期时间（秒）
    
    # ========== 告警模块配置 ==========
    alert_cooldown: int = 300  # 告警冷却时间（秒）
    alert_request_timeout: int = 5  # 告警请求超时（秒）
```

### 2.2 环境变量配置

在 `backend/.env` 中可以覆盖默认配置：

```env
# 交易引擎配置
MAX_TRADES_PER_SECOND=5
MAX_TRADES_PER_DAY=1000
NIGHT_POSITION_LIMIT=10

# 风险管理配置
CIRCUIT_BREAKER_THRESHOLDS=[0.05,0.07]
MAX_CONSECUTIVE_LOSS_DAYS=3

# 账户管理配置
DEFAULT_INITIAL_BALANCE=100000.0

# 价格服务配置
TRADING_HOURS_SYNC_INTERVAL=1.0
MARKET_CLOSED_SYNC_INTERVAL=30.0

# 缓存配置
MAX_MEMORY_CACHE_SIZE=5000
CACHE_RETRY_INTERVAL=60

# 监控配置
MONITOR_INTERVAL=60
ALERT_RETENTION_DAYS=1
MAX_ALERT_COUNT=100

# 定时任务配置
LOG_RETENTION_DAYS=365
BACKUP_HOUR=2
CLEANUP_HOUR=3
VERIFY_HOUR=4
```

## 三、数据库设计

### 3.1 新增配置表（可选）

如果需要动态配置，可以创建配置表：

```sql
CREATE TABLE system_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    config_key VARCHAR(100) UNIQUE NOT NULL,
    config_value TEXT NOT NULL,
    config_type VARCHAR(20) DEFAULT 'string',  -- string, int, float, bool, json
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 插入默认配置
INSERT INTO system_config (config_key, config_value, config_type, description) VALUES
('max_trades_per_second', '5', 'int', '每秒最大交易次数'),
('max_trades_per_day', '1000', 'int', '每日最大交易次数'),
('night_position_limit', '10', 'int', '夜盘最大持仓手数'),
('circuit_breaker_thresholds', '[0.05, 0.07]', 'json', '熔断机制阈值'),
('default_initial_balance', '100000.0', 'float', '默认初始资金');
```

### 3.2 品种信息表扩展

为解决品种名称映射硬编码问题，扩展现有品种表：

```sql
-- 如果品种表不存在，创建品种表
CREATE TABLE IF NOT EXISTS instruments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol VARCHAR(20) UNIQUE NOT NULL,  -- 品种代码
    name VARCHAR(50) NOT NULL,  -- 品种名称
    exchange VARCHAR(20) NOT NULL,  -- 交易所
    multiplier FLOAT NOT NULL,  -- 合约乘数
    min_price FLOAT NOT NULL,  -- 最小变动价位
    trading_hours VARCHAR(100),  -- 交易时间
    is_active BOOLEAN DEFAULT TRUE,  -- 是否活跃
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 插入常见品种
INSERT OR IGNORE INTO instruments (symbol, name, exchange, multiplier, min_price) VALUES
('cu', '铜', 'SHFE', 5.0, 10.0),
('al', '铝', 'SHFE', 5.0, 5.0),
('zn', '锌', 'SHFE', 5.0, 5.0),
('rb', '螺纹钢', 'SHFE', 10.0, 1.0),
('hc', '热轧卷板', 'SHFE', 10.0, 1.0),
('au', '黄金', 'SHFE', 1000.0, 0.02),
('ag', '白银', 'SHFE', 15.0, 1.0),
('m', '豆粕', 'DCE', 10.0, 1.0),
('y', '豆油', 'DCE', 10.0, 2.0),
('c', '玉米', 'DCE', 10.0, 1.0),
('p', '棕榈油', 'DCE', 10.0, 2.0),
('l', '塑料', 'DCE', 5.0, 1.0),
('pp', '聚丙烯', 'DCE', 5.0, 1.0),
('v', 'PVC', 'DCE', 5.0, 1.0),
('j', '焦炭', 'DCE', 100.0, 0.5),
('jm', '焦煤', 'DCE', 60.0, 0.5),
('i', '铁矿石', 'DCE', 100.0, 0.5),
('IF', '沪深300股指', 'CFFEX', 300.0, 0.2),
('IC', '中证500股指', 'CFFEX', 200.0, 0.2),
('IH', '上证50股指', 'CFFEX', 300.0, 0.2);
```

## 四、核心逻辑修复方案

### 4.1 交易引擎重连逻辑修复

**文件**：`backend/executor/future_executor.py`

**问题**：`reconnect` 方法只是模拟重连，没有真正调用 `connect` 方法

**修复方案**：

```python
def reconnect(self):
    """重新连接到交易服务器"""
    logger.info("正在重新连接交易服务器...")
    
    # 1. 关闭现有连接
    if self.api:
        try:
            self.api.close()
        except Exception as e:
            logger.warning(f"关闭现有连接失败: {e}")
    
    # 2. 重置状态
    self.api = None
    self.auth = None
    self.connected = False
    
    # 3. 重新连接
    try:
        self.connect()
        logger.info("重连成功")
        return True
    except Exception as e:
        logger.error(f"重连失败: {e}")
        return False
```

### 4.2 风险管理熔断机制修复

**文件**：`backend/engine/risk_manager.py`

**问题**：熔断检查顺序错误，应该先检查7%再检查5%

**修复方案**：

```python
def check_circuit_breaker(self, daily_loss_ratio: float) -> Tuple[bool, str]:
    """检查熔断机制"""
    # 从配置读取熔断阈值，并按从大到小排序
    thresholds = sorted(settings.circuit_breaker_thresholds, reverse=True)
    
    for threshold in thresholds:
        if daily_loss_ratio >= threshold:
            threshold_percent = int(threshold * 100)
            return True, f"触发{threshold_percent}%熔断机制，暂停交易"
    
    return False, ""
```

### 4.3 策略引擎状态控制修复

**文件**：`backend/engine/runner.py`

**问题**：代码强制将策略状态设置为 running，导致用户无法暂停策略

**修复方案**：

```python
def run(self):
    """运行策略引擎"""
    # 从数据库读取策略状态，而不是强制设置为 running
    db = SessionLocal()
    try:
        strategy = db.query(Strategy).filter(Strategy.id == self.strategy_id).first()
        if strategy:
            self.status = strategy.status
        else:
            logger.error(f"策略 {self.strategy_id} 不存在")
            return
    finally:
        db.close()
    
    # 只有状态为 running 时才执行策略
    while self.status == "running":
        try:
            # ... 策略执行逻辑 ...
            
            # 每次循环前检查状态
            db = SessionLocal()
            try:
                strategy = db.query(Strategy).filter(Strategy.id == self.strategy_id).first()
                if strategy:
                    self.status = strategy.status
            finally:
                db.close()
                
        except Exception as e:
            logger.error(f"策略执行错误: {e}")
            time.sleep(1)
```

### 4.4 市场总持仓数据获取修复

**文件**：`backend/engine/risk_manager.py`

**问题**：市场总持仓数据硬编码为10000

**修复方案**：

```python
def get_market_total_position(self, symbol: str) -> int:
    """从交易所API获取市场总持仓"""
    try:
        # 方法1: 从TQSDK获取
        from executor.future_executor import future_executor
        if future_executor and future_executor.api:
            tqsdk_symbol = self._format_tqsdk_symbol(symbol)
            quote = future_executor.api.get_quote(tqsdk_symbol)
            if quote and hasattr(quote, 'open_interest'):
                return int(quote.open_interest)
        
        # 方法2: 从缓存获取
        cache_key = f"market:position:{symbol}"
        cached_position = cache.get(cache_key)
        if cached_position:
            return cached_position
        
        # 方法3: 返回默认值（配置文件）
        return settings.default_market_position
        
    except Exception as e:
        logger.error(f"获取市场总持仓失败: {e}")
        return settings.default_market_position
```

### 4.5 连续亏损天数获取修复

**文件**：`backend/engine/risk_manager.py`

**问题**：连续亏损天数硬编码为0

**修复方案**：

```python
def get_consecutive_loss_days(self, user_id: int) -> int:
    """从数据库获取连续亏损天数"""
    db = SessionLocal()
    try:
        # 查询最近的交易记录
        from datetime import datetime, timedelta
        from app.models.trading_record import TradingRecord
        
        # 获取最近30天的交易记录
        thirty_days_ago = datetime.now() - timedelta(days=30)
        records = db.query(TradingRecord).filter(
            TradingRecord.user_id == user_id,
            TradingRecord.created_at >= thirty_days_ago
        ).order_by(TradingRecord.created_at.desc()).all()
        
        # 计算连续亏损天数
        consecutive_loss_days = 0
        for record in records:
            if record.pnl and record.pnl < 0:
                consecutive_loss_days += 1
            else:
                break  # 遇到盈利或平局，停止计数
        
        return consecutive_loss_days
        
    except Exception as e:
        logger.error(f"获取连续亏损天数失败: {e}")
        return 0
    finally:
        db.close()
```

## 五、公共逻辑提取方案

### 5.1 市场时间判断工具类

**新建文件**：`backend/app/utils/market_time.py`

```python
"""市场时间工具类"""
from datetime import datetime, time as Time
from typing import Tuple


class MarketTime:
    """市场时间判断工具类"""
    
    # 交易时间定义
    DAY_START1 = Time(9, 0, 0)
    DAY_END1 = Time(11, 30, 0)
    DAY_START2 = Time(13, 30, 0)
    DAY_END2 = Time(15, 0, 0)
    NIGHT_START = Time(21, 0, 0)
    NIGHT_END = Time(2, 30, 0)
    
    @staticmethod
    def is_trading_hours() -> bool:
        """判断当前是否是交易时间"""
        now = datetime.now()
        current_time = now.time()
        
        # 日盘时间判断
        if (MarketTime.DAY_START1 <= current_time <= MarketTime.DAY_END1) or \
           (MarketTime.DAY_START2 <= current_time <= MarketTime.DAY_END2):
            return True
        
        # 夜盘时间判断（跨越午夜）
        if MarketTime.NIGHT_START <= current_time or current_time <= MarketTime.NIGHT_END:
            return True
        
        return False
    
    @staticmethod
    def get_market_status() -> Tuple[str, str]:
        """获取市场状态
        
        Returns:
            Tuple[str, str]: (状态, 描述)
                状态: 'trading', 'closed', 'lunch_break', 'night_premarket'
        """
        now = datetime.now()
        current_time = now.time()
        weekday = now.weekday()
        
        # 周末
        if weekday >= 5:
            return 'closed', '周末休市'
        
        # 日盘时间
        if MarketTime.DAY_START1 <= current_time <= MarketTime.DAY_END1:
            return 'trading', '日盘交易中'
        
        if MarketTime.DAY_START2 <= current_time <= MarketTime.DAY_END2:
            return 'trading', '日盘交易中'
        
        # 午休
        if Time(11, 30, 0) <= current_time <= Time(13, 0, 0):
            return 'lunch_break', '午休'
        
        # 夜盘时间
        if MarketTime.NIGHT_START <= current_time or current_time <= MarketTime.NIGHT_END:
            return 'trading', '夜盘交易中'
        
        # 其他时间
        return 'closed', '休市'
    
    @staticmethod
    def get_sleep_time() -> int:
        """获取建议的睡眠时间（秒）"""
        status, _ = MarketTime.get_market_status()
        now = datetime.now()
        weekday = now.weekday()
        current_time = now.time()
        
        if status == 'trading':
            return 1  # 交易时间：1秒
        elif status == 'lunch_break':
            return 120  # 午休：2分钟
        elif weekday >= 5:
            return 1800  # 周末：30分钟
        elif Time(3, 0, 0) <= current_time <= Time(8, 30, 0):
            return 600  # 深夜：10分钟
        else:
            return 300  # 其他：5分钟
```

### 5.2 品种信息工具类

**新建文件**：`backend/app/utils/instrument.py`

```python
"""品种信息工具类"""
from typing import Optional, Dict
from app.db import SessionLocal
from app.core.cache import cache
import logging

logger = logging.getLogger(__name__)


class InstrumentHelper:
    """品种信息工具类"""
    
    @staticmethod
    def get_instrument_info(symbol: str) -> Optional[Dict]:
        """获取品种信息
        
        Args:
            symbol: 品种代码
            
        Returns:
            Dict: 品种信息，包含 name, exchange, multiplier 等
        """
        # 从缓存获取
        cache_key = f"instrument:{symbol}"
        cached_info = cache.get(cache_key)
        if cached_info:
            return cached_info
        
        # 从数据库获取
        db = SessionLocal()
        try:
            from app.models.instrument import Instrument
            instrument = db.query(Instrument).filter(
                Instrument.symbol == symbol
            ).first()
            
            if instrument:
                info = {
                    'symbol': instrument.symbol,
                    'name': instrument.name,
                    'exchange': instrument.exchange,
                    'multiplier': instrument.multiplier,
                    'min_price': instrument.min_price,
                    'trading_hours': instrument.trading_hours
                }
                # 缓存1小时
                cache.set(cache_key, info, expire=3600)
                return info
            
        except Exception as e:
            logger.error(f"获取品种信息失败: {e}")
        finally:
            db.close()
        
        return None
    
    @staticmethod
    def get_instrument_name(symbol: str) -> str:
        """获取品种名称"""
        info = InstrumentHelper.get_instrument_info(symbol)
        return info.get('name', symbol) if info else symbol
    
    @staticmethod
    def get_multiplier(symbol: str) -> float:
        """获取合约乘数"""
        info = InstrumentHelper.get_instrument_info(symbol)
        return info.get('multiplier', 10.0) if info else 10.0
```

## 六、测试方案

### 6.1 单元测试

为每个修复的模块编写单元测试：

```python
# tests/test_risk_manager.py
def test_circuit_breaker_order():
    """测试熔断机制检查顺序"""
    risk_manager = RiskManager()
    
    # 测试5%亏损
    triggered, msg = risk_manager.check_circuit_breaker(0.05)
    assert triggered == True
    assert "5%" in msg
    
    # 测试7%亏损
    triggered, msg = risk_manager.check_circuit_breaker(0.07)
    assert triggered == True
    assert "7%" in msg

# tests/test_future_executor.py
def test_reconnect():
    """测试重连逻辑"""
    executor = FutureExecutor()
    executor.connect()
    
    # 模拟断开连接
    executor.connected = False
    
    # 测试重连
    result = executor.reconnect()
    assert result == True
    assert executor.connected == True

# tests/test_market_time.py
def test_is_trading_hours():
    """测试交易时间判断"""
    from app.utils.market_time import MarketTime
    from datetime import datetime
    
    # 测试交易时间（假设现在是交易时间）
    # 实际测试时需要mock datetime
    result = MarketTime.is_trading_hours()
    assert isinstance(result, bool)
```

### 6.2 集成测试

测试整个交易流程：

```python
# tests/test_trading_flow.py
def test_complete_trading_flow():
    """测试完整交易流程"""
    # 1. 登录
    # 2. 获取账户信息
    # 3. 获取持仓
    # 4. 执行平仓
    # 5. 验证结果
    pass
```

### 6.3 压力测试

测试系统在高负载下的表现：

```python
# tests/test_performance.py
def test_high_frequency_trading():
    """测试高频交易"""
    # 模拟高频交易场景
    pass

def test_cache_performance():
    """测试缓存性能"""
    # 测试缓存在高并发下的表现
    pass
```

## 七、实施步骤

### 7.1 第一阶段：配置文件扩展（1-2小时）

1. 扩展 `config.py`，添加所有配置项
2. 更新 `.env` 文件，设置合理的默认值
3. 验证配置加载正确

### 7.2 第二阶段：核心逻辑修复（3-4小时）

1. 修复交易引擎重连逻辑
2. 修复风险管理熔断机制
3. 修复策略引擎状态控制
4. 修复市场总持仓数据获取
5. 修复连续亏损天数获取

### 7.3 第三阶段：硬编码消除（2-3小时）

1. 消除交易引擎中的硬编码
2. 消除风险管理模块中的硬编码
3. 消除价格服务模块中的硬编码
4. 消除缓存模块中的硬编码
5. 消除监控模块中的硬编码

### 7.4 第四阶段：公共逻辑提取（1-2小时）

1. 创建市场时间工具类
2. 创建品种信息工具类
3. 重构现有代码，使用新的工具类

### 7.5 第五阶段：测试验证（2-3小时）

1. 编写单元测试
2. 编写集成测试
3. 执行全面测试
4. 修复发现的问题

### 7.6 第六阶段：部署上线（1小时）

1. 备份数据库
2. 更新代码
3. 重启服务
4. 验证功能正常

## 八、风险评估

### 8.1 技术风险

- **配置项过多**：可能导致配置管理复杂
  - 缓解措施：提供合理的默认值，添加配置验证

- **数据库性能**：新增查询可能影响性能
  - 缓解措施：使用缓存，优化查询

- **兼容性问题**：修改可能影响现有功能
  - 缓解措施：充分测试，逐步发布

### 8.2 业务风险

- **交易中断**：修复过程中可能影响交易
  - 缓解措施：在非交易时间进行修复

- **风险控制失效**：修改风险控制逻辑可能引入新问题
  - 缓解措施：充分测试，保留原有逻辑作为备份

## 九、总结

本设计方案通过以下措施解决了后端逻辑不严谨的问题：

1. **配置化**：将所有硬编码参数移到配置文件中
2. **逻辑修复**：修复了熔断机制、重连逻辑等核心逻辑错误
3. **代码重构**：提取公共逻辑，减少代码重复
4. **测试保障**：通过单元测试、集成测试确保修复质量

预计总工作量：10-15小时，可在1-2天内完成。
