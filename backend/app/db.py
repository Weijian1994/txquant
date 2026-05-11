from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import StaticPool, QueuePool

from app.config import settings

# 数据库连接池配置
if "sqlite" in settings.database_url:
    # SQLite 默认支持 QueuePool
    # check_same_thread=False 允许在多线程中使用同一连接
    engine = create_engine(
        settings.database_url,
        connect_args={
            "check_same_thread": False,
            "timeout": 30  # SQLite 等待锁释放的时间
        },
        poolclass=QueuePool,
        pool_size=10,
        max_overflow=20,
        pool_timeout=60,
        pool_pre_ping=True,  # 连接前检查连接是否有效
        pool_recycle=3600,  # 1小时后回收连接，避免连接超时
        echo=False  # 生产环境关闭 SQL 日志
    )

    # 启用 SQLite WAL 模式以提高并发性能
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()
else:
    # 对于其他数据库（MySQL/PostgreSQL），使用 QueuePool
    engine = create_engine(
        settings.database_url,
        poolclass=QueuePool,
        pool_size=10,
        max_overflow=20,
        pool_timeout=60,
        pool_pre_ping=True,  # 连接前检查连接是否有效
        pool_recycle=3600,  # 1小时后回收连接，避免连接超时
        echo=False
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
