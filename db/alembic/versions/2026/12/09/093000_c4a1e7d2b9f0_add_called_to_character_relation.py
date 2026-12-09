"""add called to character_relation: the name character_1 knows character_2 by

Revision ID: c4a1e7d2b9f0
Revises: 5b1e0c7d9a24
Create Date: 2026-12-09 09:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'c4a1e7d2b9f0'
down_revision: Union[str, Sequence[str], None] = '5b1e0c7d9a24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("character_relation", sa.Column(
        "called", sa.String(), nullable=True,
        comment="`character_1` が `character_2` を知っている呼び名(通り名・あだ名・表向きの名)。埋まっていれば、"
                "`character_1` の人物役には `character_2` の本当の名前・外見・芯・来歴を渡さず、この呼び名と関係の説明だけを渡す"))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("character_relation", "called")
