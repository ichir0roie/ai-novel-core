"""drop location active_random_generation

Revision ID: 7d5f7fb87dd4
Revises: d1e618624771
Create Date: 2026-12-20 22:51:42

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '7d5f7fb87dd4'
down_revision: Union[str, Sequence[str], None] = 'd1e618624771'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column('location', 'active_random_generation')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column('location', sa.Column(
        'active_random_generation', sa.Boolean(), server_default=sa.false(), nullable=False,
        comment='ランダム生成の対象にするか。出来事の生成で新設された子の場所は親の値を継ぐ。'
                '場所を名指しする出来事の生成(GenerateEvent)はこの値を見ない'))
    op.alter_column('location', 'active_random_generation', server_default=None)
