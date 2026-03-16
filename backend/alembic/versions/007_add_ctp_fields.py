"""add ctp fields to future_accounts

Revision ID: 007
Revises: 006
Create Date: 2026-03-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "007"
down_revision: Union[str, None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("future_accounts", sa.Column("ctp_app_id", sa.String(length=100), nullable=True))
    op.add_column("future_accounts", sa.Column("ctp_auth_code", sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column("future_accounts", "ctp_auth_code")
    op.drop_column("future_accounts", "ctp_app_id")
