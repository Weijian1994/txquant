from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.pool import NullPool

from app.config import settings

# 为SQLite使用NullPool，避免连接池溢出问题
if "sqlite" in settings.database_url:
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
        poolclass=NullPool
    )
else:
    # 对于其他数据库，使用更大的连接池
    engine = create_engine(
        settings.database_url,
        pool_size=10,
        max_overflow=20,
        pool_timeout=60
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
