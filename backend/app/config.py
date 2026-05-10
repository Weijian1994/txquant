from pathlib import Path

from pydantic import ConfigDict
from pydantic_settings import BaseSettings

# 固定从 backend 目录加载 .env，避免从项目根启动 uvicorn 时读不到
_BACKEND_DIR = Path(__file__).resolve().parent.parent
_ENV_FILE = _BACKEND_DIR / ".env"


class Settings(BaseSettings):
    model_config = ConfigDict(
        env_file=str(_ENV_FILE) if _ENV_FILE.exists() else ".env",
        extra="ignore",
    )
    # 使用正确的SQLite连接字符串格式，确保在Windows上也能正确解析
    database_url: str = f"sqlite:///{_BACKEND_DIR.as_posix()}/txquant.db"
    app_env: str = "dev"  # dev/test/prod
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24
    allowed_origins: list[str] = ["*"]  # 跨域限制
    encryption_key: str = ""  # base64 32-byte key for Fernet; empty = no encrypt
    upload_dir: str = "./uploads"
    # 首次部署：users 表为空时，若设置则创建初始用户（生产建议必设）
    initial_username: str = "admin"
    initial_password: str = "Admin123456!"
    # 登录限流：同一 IP 在窗口内失败次数超过阈值则返回 429（默认关，生产可设 true）
    login_rate_limit_enabled: bool = False
    login_rate_limit_max_failures: int = 5
    login_rate_limit_window_seconds: int = 900  # 15 分钟
    # 模拟账号配置
    # 期货模拟账号
    future_sim_account_id: str = ""
    future_sim_password: str = ""
    # 期货实盘账号
    future_real_account_id: str = ""
    future_real_password: str = ""
    # 股票模拟账号
    stock_sim_account_id: str = ""
    stock_sim_password: str = ""
    # TQSDK实盘配置
    tq_future_company: str = "H徽商期货"
    tq_auth_username: str = ""
    tq_auth_password: str = ""
    tq_auth_fallback_to_sim: bool = False

    real_trading_mode: str = ""
    real_trading_margin_safety_factor: float = 1.05
    real_trading_min_available_buffer: float = 0.0

    @property
    def effective_tq_auth_username(self):
        if self.tq_auth_username:
            return self.tq_auth_username
        if self.tq_auth_fallback_to_sim and self.future_sim_account_id:
            return self.future_sim_account_id
        return ""
    
    @property
    def effective_tq_auth_password(self):
        if self.tq_auth_password:
            return self.tq_auth_password
        if self.tq_auth_fallback_to_sim and self.future_sim_password:
            return self.future_sim_password
        return ""

    @property
    def effective_real_trading_mode(self):
        mode = (self.real_trading_mode or "").strip().lower()
        if mode in {"auto", "armed"}:
            return mode
        return "auto" if (self.app_env or "").lower() == "dev" else "armed"

    @property
    def real_trading_requires_arm(self) -> bool:
        return self.effective_real_trading_mode != "auto"
    # Redis 配置
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str = ""  # 默认无密码
    redis_max_connections: int = 50  # 连接池最大连接数
    # 告警通知配置
    alert_type: str = "dingtalk"  # dingtalk / wecom
    alert_webhook_url: str = ""  # 钉钉/企业微信机器人 Webhook
    # 交易时间检查配置
    enable_trading_day_check: bool = False  # 是否启用交易日和交易时间检查
    # 交易引擎配置
    max_trades_per_second: int = 5  # 每秒最大交易次数
    max_trades_per_day: int = 1000  # 每日最大交易次数
    night_position_limit: int = 10  # 夜盘最大持仓手数
    # 风险管理配置
    circuit_breaker_thresholds: list[float] = [0.05, 0.07]  # 5%, 7%
    market_concentration_threshold: float = 0.1  # 单品种持仓不超过市场总持仓的10%
    max_consecutive_loss_days: int = 3  # 连续亏损天数阈值
    consecutive_loss_limit_ratio: float = 0.5  # 连续亏损后仓位限制比例
    default_market_position: int = 10000  # 默认市场总持仓（当API获取失败时使用）
    # 账户管理配置
    default_initial_balance: float = 100000.0  # 默认初始资金
    # 价格服务配置
    trading_hours_sync_interval: float = 1.0  # 交易时间内同步间隔（秒）
    market_closed_sync_interval: float = 30.0  # 收盘后同步间隔（秒）
    trading_hours_price_expire: int = 10  # 交易时间内价格缓存过期时间（秒）
    market_closed_price_expire: int = 300  # 收盘后价格缓存过期时间（秒）
    # 缓存配置
    max_memory_cache_size: int = 5000  # 最大内存缓存条目数
    cache_retry_interval: int = 60  # 缓存重试间隔（秒）
    redis_connect_timeout: int = 5  # Redis连接超时（秒）
    redis_socket_timeout: int = 5  # Redis读写超时（秒）
    # 监控配置
    monitor_interval: int = 60  # 监控间隔（秒）
    alert_retention_days: int = 1  # 告警保留天数
    max_alert_count: int = 100  # 最大告警数量
    alert_cpu_usage: float = 80.0  # CPU使用率告警阈值
    alert_memory_usage: float = 85.0  # 内存使用率告警阈值
    alert_disk_usage: float = 80.0  # 磁盘使用率告警阈值
    alert_api_error_rate: float = 0.1  # API错误率告警阈值
    alert_api_response_time: int = 1000  # API响应时间告警阈值（毫秒）
    # 定时任务配置
    log_retention_days: int = 365  # 日志保留天数（改为1年）
    backup_hour: int = 2  # 备份执行时间（小时）
    cleanup_hour: int = 3  # 清理执行时间（小时）
    verify_hour: int = 4  # 验证执行时间（小时）
    # WebSocket监控配置
    max_ws_history: int = 1000  # WebSocket最大历史记录数
    max_message_times: int = 100  # 最大消息处理时间记录数
    max_resource_metrics: int = 100  # 最大资源指标记录数
    max_connection_history_return: int = 50  # 返回的连接历史记录数
    # 依赖注入配置
    user_exists_cache_expire: int = 600  # 用户存在缓存过期时间（秒）
    # 告警模块配置
    alert_cooldown: int = 300  # 告警冷却时间（秒）
    alert_request_timeout: int = 5  # 告警请求超时（秒）
    # 交易引擎配置
    trading_enabled: bool = False
    auto_start_trading_engine: bool = False  # 是否自动开启交易引擎
    # 订单超时设置
    order_timeout_seconds: int = 300  # 默认5分钟
    enable_auto_cancel: bool = True  # 是否启用自动撤单

    debug_mock_tq_records: bool = True  # 执行器不可用时是否返回模拟委托/成交记录（仅建议 dev/test）

    disable_proxy_for_tqsdk: bool = False
    tqsdk_connect_timeout_seconds: int = 30
    tqsdk_update_deadline_seconds: float = 0.5
    tqsdk_td_url_override: str = ""
    price_service_mode: str = "sim"


settings = Settings()
