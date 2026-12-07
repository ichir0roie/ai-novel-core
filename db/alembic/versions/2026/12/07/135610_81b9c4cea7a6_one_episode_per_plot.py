"""one episode per plot

Revision ID: 81b9c4cea7a6
Revises: 4757f975478d
Create Date: 2026-12-07 13:56:10.660497

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '81b9c4cea7a6'
down_revision: Union[str, Sequence[str], None] = '4757f975478d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 話とプロットを一対一にする。一つのプロットに話が二つ以上付いていれば止まる(先に `ops/` でプロットを分けて直す)。
    # 名前は schema の `unique=True` で表を作ったときと同じ(PostgreSQL の既定の名前)にする
    op.drop_index(op.f('ix_episode_plot_id'), table_name='episode')
    op.create_unique_constraint('episode_plot_id_key', 'episode', ['plot_id'])
    op.alter_column('episode', 'plot_id', existing_type=sa.INTEGER(), existing_nullable=False,
                    comment='この話のプロット。話とプロットは一対一。題・時刻・登場人物・場所もプロットが持つ', existing_comment='この話のプロット。一つのプロットに話がいくつか付くこともある。題・時刻・登場人物・場所もプロットが持つ')


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column('episode', 'plot_id', existing_type=sa.INTEGER(), existing_nullable=False,
                    comment='この話のプロット。一つのプロットに話がいくつか付くこともある。題・時刻・登場人物・場所もプロットが持つ', existing_comment='この話のプロット。話とプロットは一対一。題・時刻・登場人物・場所もプロットが持つ')
    op.drop_constraint('episode_plot_id_key', 'episode', type_='unique')
    op.create_index(op.f('ix_episode_plot_id'), 'episode', ['plot_id'], unique=False)
