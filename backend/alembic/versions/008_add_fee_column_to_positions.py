"""Add fee column to positions

Revision ID: 008
Revises: 007
Create Date: 2026-03-20 22:45:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '008'
down_revision = '007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 添加fee字段到positions表
    op.add_column('positions', sa.Column('fee', sa.Float(), nullable=True, default=0.0))


def downgrade() -> None:
    # 移除fee字段
    op.drop_column('positions', 'fee')
