"""Add mode field to Position

Revision ID: fe0635b49674
Revises: 007
Create Date: 2026-03-19 18:29:49.167695

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fe0635b49674'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 检查 positions 表是否存在
    from sqlalchemy import inspect
    conn = op.get_bind()
    inspector = inspect(conn)
    
    if 'positions' in inspector.get_table_names():
        # 检查 mode 字段是否已经存在
        columns = [column['name'] for column in inspector.get_columns('positions')]
        if 'mode' not in columns:
            # 添加 mode 字段到 Position 表
            op.add_column('positions', sa.Column('mode', sa.String(length=10), nullable=True, default='sim'))
            
            # 更新现有数据的 mode 字段为默认值 'sim'
            op.execute("UPDATE positions SET mode = 'sim' WHERE mode IS NULL")


def downgrade() -> None:
    # 从 Position 表中删除 mode 字段
    op.drop_column('positions', 'mode')
