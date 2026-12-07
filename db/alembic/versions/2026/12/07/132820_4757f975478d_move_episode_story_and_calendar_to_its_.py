"""move episode story and calendar to its plot

Revision ID: 4757f975478d
Revises: 2caf84f2c1c7
Create Date: 2026-12-07 13:28:20.147653

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4757f975478d'
down_revision: Union[str, Sequence[str], None] = '2caf84f2c1c7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 話の作品・暦を話のプロットに写してから、話の列を消す(話を書くときに揃えてきたので、写しても値は変わらないはず)。
    # 写すだけなので、プロットの直した時刻(`updated_at`)は動かさない
    op.execute('ALTER TABLE plot DISABLE TRIGGER set_updated_at')
    op.execute('''
        UPDATE plot SET story_id = episode.story_id, custom_stamp_id = episode.custom_stamp_id
        FROM episode WHERE episode.plot_id = plot.id
          AND (plot.story_id IS DISTINCT FROM episode.story_id OR plot.custom_stamp_id <> episode.custom_stamp_id)
    ''')
    op.execute('ALTER TABLE plot ENABLE TRIGGER set_updated_at')
    op.drop_index(op.f('ix_episode_custom_stamp_id'), table_name='episode')
    op.drop_constraint(op.f('episode_custom_stamp_id_fkey'), 'episode', type_='foreignkey')
    op.drop_constraint(op.f('episode_story_id_fkey'), 'episode', type_='foreignkey')
    op.drop_column('episode', 'story_id')
    op.drop_column('episode', 'custom_stamp_id')


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column('episode', sa.Column('custom_stamp_id', sa.INTEGER(), autoincrement=False, nullable=True,
                                       comment='この行と子の行の時刻を数える暦'))
    op.add_column('episode', sa.Column('story_id', sa.INTEGER(), autoincrement=False, nullable=True,
                                       comment='属する作品。章の話は章の作品に付け、書くときは親の作品の筋書きまでたどる'))
    op.execute('''
        UPDATE episode SET story_id = plot.story_id, custom_stamp_id = plot.custom_stamp_id
        FROM plot WHERE episode.plot_id = plot.id
    ''')
    op.alter_column('episode', 'custom_stamp_id', existing_type=sa.INTEGER(), nullable=False)
    op.alter_column('episode', 'story_id', existing_type=sa.INTEGER(), nullable=False)
    op.create_foreign_key(op.f('episode_story_id_fkey'), 'episode', 'story', ['story_id'], ['id'])
    op.create_foreign_key(op.f('episode_custom_stamp_id_fkey'), 'episode', 'custom_stamp', ['custom_stamp_id'], ['id'])
    op.create_index(op.f('ix_episode_custom_stamp_id'), 'episode', ['custom_stamp_id'], unique=False)
