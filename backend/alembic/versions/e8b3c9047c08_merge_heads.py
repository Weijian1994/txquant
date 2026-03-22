"""merge heads

Revision ID: e8b3c9047c08
Revises: 008, fe0635b49674
Create Date: 2026-03-22 20:58:10.161644

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e8b3c9047c08'
down_revision: Union[str, None] = ('008', 'fe0635b49674')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
