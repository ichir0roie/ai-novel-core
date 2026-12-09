"""add membership to character_relation: character_1 belongs to the organization character_2

Revision ID: 7d2f9a1c3e58
Revises: c4a1e7d2b9f0
Create Date: 2026-12-09 10:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '7d2f9a1c3e58'
down_revision: Union[str, Sequence[str], None] = 'c4a1e7d2b9f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("character_relation", sa.Column(
        "membership", sa.Boolean(), nullable=False, server_default="false",
        comment="`character_1` が組織(種別が組織などの `character_2`)に属している関係か。関係の名前が組織の中の役割になる。"
                "組織を知っているだけの関係は false"))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("character_relation", "membership")
