"""drop location knowers: knowers are characters only

Revision ID: 5b1e0c7d9a24
Revises: a6ddd45d0361
Create Date: 2026-12-07 23:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '5b1e0c7d9a24'
down_revision: Union[str, Sequence[str], None] = 'a6ddd45d0361'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (表, 知られる行の列)
_TABLES = (
    ("character_history_knower", "character_history_id"),
    ("character_skill_history_knower", "character_skill_history_id"),
    ("idea_history_knower", "idea_history_id"),
    ("location_history_knower", "location_history_id"),
)


def upgrade() -> None:
    """Upgrade schema."""
    for table, _subject in _TABLES:
        # 知る場所の行は、知る人物だけの表に残せない
        op.execute(sa.text(f"DELETE FROM {table} WHERE location_id IS NOT NULL"))
        op.drop_constraint(f"ck_{table}_one_knower", table, type_="check")
        # 列を消すと、外部キー・索引・(知られる行, 場所)の一意制約も一緒に消える
        op.drop_column(table, "location_id")
        op.alter_column(table, "knower_id", existing_type=sa.Integer(), nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    for table, subject in _TABLES:
        op.alter_column(table, "knower_id", existing_type=sa.Integer(), nullable=True)
        op.add_column(table, sa.Column(
            "location_id", sa.Integer(), nullable=True,
            comment="知る場所。その時刻にこの場所(配下も含む)に住む人物が知る"))
        op.create_foreign_key(op.f(f"{table}_location_id_fkey"), table, "location", ["location_id"], ["id"])
        op.create_index(op.f(f"ix_{table}_location_id"), table, ["location_id"], unique=False)
        op.create_unique_constraint(None, table, [subject, "location_id"])
        op.create_check_constraint(f"ck_{table}_one_knower", table, "(knower_id IS NULL) <> (location_id IS NULL)")
