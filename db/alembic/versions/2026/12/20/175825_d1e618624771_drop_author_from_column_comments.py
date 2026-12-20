"""drop author from column comments

Revision ID: d1e618624771
Revises: 157d3b7379b0
Create Date: 2026-12-20 17:58:25

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'd1e618624771'
down_revision: Union[str, Sequence[str], None] = '157d3b7379b0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column('character', 'plot',
               existing_type=sa.VARCHAR(),
               comment='その人物について進めたい筋書き',
               existing_comment='その人物について作者が進めたい筋書き',
               existing_nullable=True)
    op.alter_column('character_skill', 'text',
               existing_type=sa.VARCHAR(),
               comment='スキルの本質(何ができるか・仕組み・限界)。人物役には渡さない',
               existing_comment='スキルの本質(何ができるか・仕組み・限界)。作者だけが読み、人物役には渡さない',
               existing_nullable=False)
    op.alter_column('social_group', 'name',
               existing_type=sa.VARCHAR(),
               comment='群れの本当の名(成員が使う名)',
               existing_comment='群れの本当の名(成員と作者が使う名)',
               existing_nullable=False)
    op.alter_column('social_group', 'plot',
               existing_type=sa.VARCHAR(),
               comment='群れの筋書き。人物役には渡さない',
               existing_comment='群れの筋書き。作者だけが読む',
               existing_nullable=True)
    op.alter_column('event_action', 'fixed_event_id',
               existing_type=sa.INTEGER(),
               comment='出来事の予定で決まった一時間なら、その出来事',
               existing_comment='作者の出来事の予定で決まった一時間なら、その出来事',
               existing_nullable=True)
    op.alter_column('event_action', 'fixed_episode_id',
               existing_type=sa.INTEGER(),
               comment='話の予定で決まった一時間なら、その話',
               existing_comment='作者の話の予定で決まった一時間なら、その話',
               existing_nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column('character', 'plot',
               existing_type=sa.VARCHAR(),
               comment='その人物について作者が進めたい筋書き',
               existing_comment='その人物について進めたい筋書き',
               existing_nullable=True)
    op.alter_column('character_skill', 'text',
               existing_type=sa.VARCHAR(),
               comment='スキルの本質(何ができるか・仕組み・限界)。作者だけが読み、人物役には渡さない',
               existing_comment='スキルの本質(何ができるか・仕組み・限界)。人物役には渡さない',
               existing_nullable=False)
    op.alter_column('social_group', 'name',
               existing_type=sa.VARCHAR(),
               comment='群れの本当の名(成員と作者が使う名)',
               existing_comment='群れの本当の名(成員が使う名)',
               existing_nullable=False)
    op.alter_column('social_group', 'plot',
               existing_type=sa.VARCHAR(),
               comment='群れの筋書き。作者だけが読む',
               existing_comment='群れの筋書き。人物役には渡さない',
               existing_nullable=True)
    op.alter_column('event_action', 'fixed_event_id',
               existing_type=sa.INTEGER(),
               comment='作者の出来事の予定で決まった一時間なら、その出来事',
               existing_comment='出来事の予定で決まった一時間なら、その出来事',
               existing_nullable=True)
    op.alter_column('event_action', 'fixed_episode_id',
               existing_type=sa.INTEGER(),
               comment='作者の話の予定で決まった一時間なら、その話',
               existing_comment='話の予定で決まった一時間なら、その話',
               existing_nullable=True)
