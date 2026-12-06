"""require plot for every episode

Revision ID: 9c0f9bef222e
Revises: 0b27d2a998cf
Create Date: 2026-12-06 20:57:49.100769

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9c0f9bef222e'
down_revision: Union[str, Sequence[str], None] = '0b27d2a998cf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # プロットの無い話に、話の作品・暦・題・時刻で空のプロットを付ける(入口がプロットを足すときと同じ値)。
    # 結ぶだけなので、話の直した時刻(`updated_at`)は動かさない
    op.execute('ALTER TABLE episode DISABLE TRIGGER set_updated_at')
    op.execute('''
        DO $$
        DECLARE
            e record;
            new_plot_id integer;
        BEGIN
            FOR e IN SELECT id, story_id, custom_stamp_id, title, start, "end", origin
                     FROM episode WHERE plot_id IS NULL ORDER BY id LOOP
                INSERT INTO plot (story_id, custom_stamp_id, name, text, start, "end", origin)
                VALUES (e.story_id, e.custom_stamp_id, e.title, '', e.start, e."end", e.origin)
                RETURNING id INTO new_plot_id;
                UPDATE episode SET plot_id = new_plot_id WHERE id = e.id;
            END LOOP;
        END $$
    ''')
    op.execute('ALTER TABLE episode ENABLE TRIGGER set_updated_at')
    op.alter_column('episode', 'plot_id',
               existing_type=sa.INTEGER(),
               nullable=False,
               existing_comment='この話のプロット(一対一)。登場人物・場所もプロットが持つ')
    op.drop_constraint('episode_plot_id_fkey', 'episode', type_='foreignkey')
    op.create_foreign_key('episode_plot_id_fkey', 'episode', 'plot', ['plot_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('episode_plot_id_fkey', 'episode', type_='foreignkey')
    op.create_foreign_key('episode_plot_id_fkey', 'episode', 'plot', ['plot_id'], ['id'], ondelete='SET NULL')
    op.alter_column('episode', 'plot_id',
               existing_type=sa.INTEGER(),
               nullable=True,
               existing_comment='この話のプロット(一対一)。登場人物・場所もプロットが持つ')
