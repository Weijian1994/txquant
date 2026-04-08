"""add partial_filled status to orders

Revision ID: 011
Revises: 010
Create Date: 2026-04-09

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '011'
down_revision = '010'
branch_labels = None
depends_on = None


def upgrade():
    # 修改order_status枚举，添加partial_filled状态
    # SQLite不支持直接修改枚举，需要创建新表、迁移数据、删除旧表、重命名新表
    
    # 创建临时表，包含新的枚举值
    op.execute("""
        CREATE TABLE orders_new (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            order_id VARCHAR(50),
            symbol VARCHAR(20),
            direction VARCHAR(4) CHECK(direction IN ('buy', 'sell')),
            volume FLOAT,
            price FLOAT,
            status VARCHAR(20) CHECK(status IN ('pending', 'submitted', 'partial_filled', 'filled', 'canceled', 'rejected')),
            market VARCHAR(6) CHECK(market IN ('stock', 'future')),
            pnl FLOAT,
            fee FLOAT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 复制数据
    op.execute("""
        INSERT INTO orders_new (id, user_id, order_id, symbol, direction, volume, price, status, market, pnl, fee, created_at, updated_at)
        SELECT id, user_id, order_id, symbol, direction, volume, price, status, market, pnl, fee, created_at, updated_at
        FROM orders
    """)
    
    # 删除旧表
    op.drop_table('orders')
    
    # 重命名新表
    op.execute("ALTER TABLE orders_new RENAME TO orders")
    
    # 创建索引
    op.create_index('ix_orders_id', 'orders', ['id'])
    op.create_index('ix_orders_order_id', 'orders', ['order_id'])
    op.create_index('ix_orders_symbol', 'orders', ['symbol'])
    op.create_index('ix_orders_status', 'orders', ['status'])
    op.create_index('ix_orders_market', 'orders', ['market'])
    op.create_index('ix_orders_user_id', 'orders', ['user_id'])


def downgrade():
    # 降级操作：移除partial_filled状态
    # 将partial_filled状态的订单改为filled状态
    op.execute("UPDATE orders SET status = 'filled' WHERE status = 'partial_filled'")
    
    # 创建临时表，不包含partial_filled状态
    op.execute("""
        CREATE TABLE orders_new (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            order_id VARCHAR(50),
            symbol VARCHAR(20),
            direction VARCHAR(4) CHECK(direction IN ('buy', 'sell')),
            volume FLOAT,
            price FLOAT,
            status VARCHAR(20) CHECK(status IN ('pending', 'submitted', 'filled', 'canceled', 'rejected')),
            market VARCHAR(6) CHECK(market IN ('stock', 'future')),
            pnl FLOAT,
            fee FLOAT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # 复制数据
    op.execute("""
        INSERT INTO orders_new (id, user_id, order_id, symbol, direction, volume, price, status, market, pnl, fee, created_at, updated_at)
        SELECT id, user_id, order_id, symbol, direction, volume, price, status, market, pnl, fee, created_at, updated_at
        FROM orders
    """)
    
    # 删除旧表
    op.drop_table('orders')
    
    # 重命名新表
    op.execute("ALTER TABLE orders_new RENAME TO orders")
    
    # 创建索引
    op.create_index('ix_orders_id', 'orders', ['id'])
    op.create_index('ix_orders_order_id', 'orders', ['order_id'])
    op.create_index('ix_orders_symbol', 'orders', ['symbol'])
    op.create_index('ix_orders_status', 'orders', ['status'])
    op.create_index('ix_orders_market', 'orders', ['market'])
    op.create_index('ix_orders_user_id', 'orders', ['user_id'])
