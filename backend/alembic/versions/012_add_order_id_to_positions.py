"""add order_id to positions

Revision ID: 012
Revises: 011
Create Date: 2026-04-13

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "012"
down_revision = "011"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("positions", sa.Column("order_id", sa.String(length=50), nullable=True))
    op.create_index("ix_positions_order_id", "positions", ["order_id"])


def downgrade():
    op.drop_index("ix_positions_order_id", table_name="positions")
    op.drop_column("positions", "order_id")

