"""account compliance backtest tables

Revision ID: 003
Revises: 002
Create Date: 2026-03-15

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "future_accounts",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.String(50), nullable=False),
        sa.Column("password_encrypted", sa.String(200), nullable=False),
        sa.Column("mode", sa.String(20), nullable=True, server_default="sim"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "compliance_future",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=True, server_default="pending"),
        sa.Column("report_data", sa.JSON(), nullable=True),
        sa.Column("agreement_signed", sa.Boolean(), nullable=True, server_default="0"),
        sa.Column("agreement_signed_at", sa.DateTime(), nullable=True),
        sa.Column("agreement_ip", sa.String(50), nullable=True),
        sa.Column("test_record_file", sa.String(200), nullable=True),
        sa.Column("confirmation_file", sa.String(200), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "backtest_tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("symbols", sa.JSON(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("initial_capital", sa.Float(), nullable=False),
        sa.Column("status", sa.String(20), nullable=True, server_default="pending"),
        sa.Column("result_file", sa.String(200), nullable=True),
        sa.Column("stats", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_backtest_tasks_id"), "backtest_tasks", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_backtest_tasks_id"), table_name="backtest_tasks")
    op.drop_table("backtest_tasks")
    op.drop_table("compliance_future")
    op.drop_table("future_accounts")
