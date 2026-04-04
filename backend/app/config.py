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
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24
    allowed_origins: list[str] = ["*"]  # 跨域限制
    encryption_key: str = ""  # base64 32-byte key for Fernet; empty = no encrypt
    upload_dir: str = "./uploads"
    # 首次部署：users 表为空时，若设置则创建初始用户（生产建议必设）
    initial_username: str = "admin"
    initial_password: str = "Aimbobox00!?"
    # 登录限流：同一 IP 在窗口内失败次数超过阈值则返回 429（默认关，生产可设 true）
    login_rate_limit_enabled: bool = False
    login_rate_limit_max_failures: int = 5
    login_rate_limit_window_seconds: int = 900  # 15 分钟
    # 模拟账号配置
    # 期货模拟账号
    future_sim_account_id: str = "18978963066"
    future_sim_password: str = "Aimbobox00!?"
    # 股票模拟账号
    stock_sim_account_id: str = "18978963066"
    stock_sim_password: str = "Aimbobox00!?"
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
    enable_trading_day_check: bool = True  # 是否启用交易日和交易时间检查


settings = Settings()
