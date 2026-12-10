"""add plot_text_history: keep the plot text before each change

Revision ID: cf8a77d800a8
Revises: ce0ff2ed0155
Create Date: 2026-12-10 09:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cf8a77d800a8'
down_revision: Union[str, Sequence[str], None] = 'ce0ff2ed0155'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('plot_text_history',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('plot_id', sa.Integer(), nullable=False, comment='プロット'),
    sa.Column('text', sa.String(), nullable=False, comment='直す前のプロットの文'),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='行を作った時刻'),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='行を最後に直した時刻'),
    sa.ForeignKeyConstraint(['plot_id'], ['plot.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_plot_text_history_plot_id'), 'plot_text_history', ['plot_id'], unique=False)
    op.execute('CREATE OR REPLACE TRIGGER set_updated_at BEFORE UPDATE ON "plot_text_history" FOR EACH ROW EXECUTE FUNCTION set_updated_at()')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_plot_text_history_plot_id'), table_name='plot_text_history')
    op.drop_table('plot_text_history')
