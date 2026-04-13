"""sync_models_v2

Revision ID: 56f02a1deee6
Revises: 012
Create Date: 2026-04-13 15:41:56.114370

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '56f02a1deee6'
down_revision: Union[str, None] = '012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. 首先更新现有数据，填充 NULL 值，确保 NOT NULL 约束不会失败
    op.execute("UPDATE instruments SET multiplier = 10.0 WHERE multiplier IS NULL")
    op.execute("UPDATE instruments SET min_price = 0.01 WHERE min_price IS NULL")
    op.execute("UPDATE instruments SET margin_rate = 0.15 WHERE margin_rate IS NULL")
    op.execute("UPDATE instruments SET limit_up_down = 0.04 WHERE limit_up_down IS NULL")
    op.execute("UPDATE instruments SET fee_rate = 0.0001 WHERE fee_rate IS NULL")
    op.execute("UPDATE instruments SET exchange = 'UNKNOWN' WHERE exchange IS NULL")

    # 2. 使用 batch_alter_table 处理 SQLite 的列修改和删除
    with op.batch_alter_table('instruments') as batch_op:
        batch_op.alter_column('exchange',
                   existing_type=sa.VARCHAR(length=10),
                   type_=sa.String(length=20),
                   existing_nullable=False)
        batch_op.alter_column('multiplier',
                   existing_type=sa.FLOAT(),
                   nullable=False)
        batch_op.alter_column('min_price',
                   existing_type=sa.FLOAT(),
                   nullable=False)
        batch_op.alter_column('margin_rate',
                   existing_type=sa.FLOAT(),
                   nullable=False)
        batch_op.alter_column('limit_up_down',
                   existing_type=sa.FLOAT(),
                   nullable=False)
        batch_op.alter_column('fee_rate',
                   existing_type=sa.FLOAT(),
                   nullable=False)
        batch_op.alter_column('volatility_level',
                   existing_type=sa.VARCHAR(length=10),
                   type_=sa.Integer(),
                   existing_nullable=True)
        
        # 尝试删除索引（如果存在）
        # 注意：SQLite 下 batch_op.drop_index 如果索引不存在可能会报错
        # 我们可以根据之前的 inspect 结果来操作，或者使用更安全的方式
        try:
            batch_op.drop_index('idx_instrument_category')
        except: pass
        try:
            batch_op.drop_index('idx_instrument_exchange_symbol')
        except: pass
        try:
            batch_op.drop_index('idx_instrument_volatility')
        except: pass
        try:
            batch_op.drop_index('ix_instruments_exchange')
        except: pass
        
        # 创建新索引
        batch_op.create_index('idx_instruments_exchange', ['exchange'], unique=False)
        
        # 删除多余列
        cols_to_drop = [
            'night_session_end', 'min_fee', 'is_deliverable', 'close_fee_rate',
            'day_session_end', 'night_session_start', 'open_fee_rate',
            'day_session_start', 'delivery_month', 'price_tick',
            'close_today_fee_rate', 'category'
        ]
        for col in cols_to_drop:
            try:
                batch_op.drop_column(col)
            except: pass

    with op.batch_alter_table('orders') as batch_op:
        batch_op.alter_column('id',
                   existing_type=sa.INTEGER(),
                   nullable=False,
                   autoincrement=True)
        # 注意：SQLite 下 Enum 的处理较复杂，这里采用简单映射
        batch_op.alter_column('status',
                   existing_type=sa.VARCHAR(length=20),
                   type_=sa.Enum('pending', 'submitted', 'partial_filled', 'filled', 'canceled', 'rejected', name='orderstatus'),
                   existing_nullable=True)


def downgrade() -> None:
    # 简单的回退逻辑
    with op.batch_alter_table('orders') as batch_op:
        batch_op.alter_column('status',
                   existing_type=sa.Enum('pending', 'submitted', 'partial_filled', 'filled', 'canceled', 'rejected', name='orderstatus'),
                   type_=sa.VARCHAR(length=20),
                   existing_nullable=True)

    with op.batch_alter_table('instruments') as batch_op:
        batch_op.create_index('ix_instruments_exchange', ['exchange'], unique=False)
        batch_op.drop_index('idx_instruments_exchange')
