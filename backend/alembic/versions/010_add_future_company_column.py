"""Add future_company column to future_accounts table

Revision ID: 010
Revises: e60dd3a18f0a
Create Date: 2026-04-08 19:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '010'
down_revision = 'e60dd3a18f0a'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Add future_company column to future_accounts table
    op.add_column('future_accounts', sa.Column('future_company', sa.String(length=100), nullable=True))


def downgrade() -> None:
    # Remove future_company column from future_accounts table
    op.drop_column('future_accounts', 'future_company')
