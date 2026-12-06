"""move episode title and times to its plot

Revision ID: 0a386a5fe79d
Revises: 9c0f9bef222e
Create Date: 2026-12-06 21:36:25

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0a386a5fe79d'
down_revision: Union[str, Sequence[str], None] = '9c0f9bef222e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 話の題・時刻を話のプロットの名前・時刻に写してから、話の列を消す(どの話にもプロットが一つある)。
    # 写すだけなので、プロットの直した時刻(`updated_at`)は動かさない
    op.execute('ALTER TABLE plot DISABLE TRIGGER set_updated_at')
    op.execute('''
        UPDATE plot SET name = episode.title, start = episode.start, "end" = episode."end"
        FROM episode WHERE episode.plot_id = plot.id
    ''')
    op.execute('ALTER TABLE plot ENABLE TRIGGER set_updated_at')
    op.drop_column('episode', 'start')
    op.drop_column('episode', 'end')
    op.drop_column('episode', 'title')
    op.alter_column('plot', 'start', existing_type=sa.BIGINT(), existing_nullable=True,
                    comment='時刻。話の付いたプロットでは話の時刻(話の題はプロットの名前)',
                    existing_comment='見取り図に置く時刻。話の時刻とは揃えない(話の付いたプロットも、話の時刻が正)')


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column('plot', 'start', existing_type=sa.BIGINT(), existing_nullable=True,
                    comment='見取り図に置く時刻。話の時刻とは揃えない(話の付いたプロットも、話の時刻が正)',
                    existing_comment='時刻。話の付いたプロットでは話の時刻(話の題はプロットの名前)')
    op.add_column('episode', sa.Column('title', sa.VARCHAR(), autoincrement=False, nullable=False, server_default='',
                                       comment='サブタイトル。本文の見出しから読む'))
    op.add_column('episode', sa.Column('end', sa.BIGINT(), autoincrement=False, nullable=True))
    op.add_column('episode', sa.Column('start', sa.BIGINT(), autoincrement=False, nullable=True,
                                       comment='話が立つ時刻。作品の中の話はこの順に並ぶ(空の話は後ろに id 順)'))
    op.execute('''
        UPDATE episode SET title = plot.name, start = plot.start, "end" = plot."end"
        FROM plot WHERE episode.plot_id = plot.id
    ''')
