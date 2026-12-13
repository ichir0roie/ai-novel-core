#!/usr/bin/env python3
"""群れの上下の行を一つ、id で指して直す。渡した欄だけを直し、同じ群れのほかの行には触れない。離れたときは `end` を付ける。
行の id は群れの `parents` の各行の `id` で読む。

    UpdateSocialGroupParent(social_group_parent_id=7, parent=SocialGroupParentChange(end="1210/03/01")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.checks import check_parents
from data_access_logic.social_group.form import SocialGroupParentChange
from data_access_logic.social_group.record import SocialGroupParentRow
from db.schema import SocialGroup, SocialGroupParent


class UpdateSocialGroupParent(CommitEntrypoint):
    def __init__(self, social_group_parent_id: int, parent: SocialGroupParentChange):
        self.social_group_parent_id = social_group_parent_id
        self.parent = parent

    def execute(self, s: Session) -> SocialGroupParentRow:
        row = common_query.get_row(s, SocialGroupParent, self.social_group_parent_id)
        self.check_exists(s, SocialGroup, self.parent.parent_social_group_id, "parent_social_group_id")
        self.parent.write_changes_to(row)
        self.finalize(s, row)
        check_parents(s, s.get_one(SocialGroup, row.social_group_id))
        return SocialGroupParentRow.model_validate(row)
