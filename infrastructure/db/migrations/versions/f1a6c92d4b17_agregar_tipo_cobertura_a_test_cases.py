"""agregar tipo_cobertura a test_cases

Revision ID: f1a6c92d4b17
Revises: 9b3e7c1a5f04
Create Date: 2026-08-30 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1a6c92d4b17'
down_revision: Union[str, Sequence[str], None] = '9b3e7c1a5f04'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "test_cases",
        sa.Column("tipo_cobertura", sa.String(length=20), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("test_cases", "tipo_cobertura")
