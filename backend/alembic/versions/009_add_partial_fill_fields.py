"""add partial fill fields to positions

Revision ID: 009
Revises: 008
Create Date: 2026-03-30

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '009'
down_revision = 'e8b3c9047c08'
branch_labels = None
depends_on = None


def upgrade():
    # 添加目标仓位字段
    op.add_column('positions', sa.Column('target_volume', sa.Float(), nullable=True))  # 默认NULL表示未设置目标
    # 添加成交比例字段
    op.add_column('positions', sa.Column('filled_percentage', sa.Float(), nullable=True, server_default=sa.text('100.0')))
    # 添加实际成交价格字段
    op.add_column('positions', sa.Column('actual_entry_price', sa.Float(), nullable=True))  # 默认NULL，实际使用时与entry_price保持一致


def downgrade():
    # 删除添加的字段
    op.drop_column('positions', 'target_volume')
    op.drop_column('positions', 'filled_percentage')
    op.drop_column('positions', 'actual_entry_price')
