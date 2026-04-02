import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from logging.config import fileConfig
from sqlalchemy import engine_from_config
from sqlalchemy.pool import StaticPool
from alembic import context
from app.db import Base
from app.config import settings
from app.models import User, Strategy, Position, Order, FutureAccount, BacktestTask, Instrument

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
config.set_main_option("sqlalchemy.url", settings.database_url)


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # 直接使用settings.database_url创建连接
    from sqlalchemy import create_engine
    connectable = create_engine(
        settings.database_url,
        poolclass=StaticPool if "sqlite" in settings.database_url else None,
        connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {}
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
