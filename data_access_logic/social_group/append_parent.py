#!/usr/bin/env python3
"""群れの上下の行(`social_group_parent`)を一つ足す。今ある行には触れない。離反は前の行に `end` を付け(`UpdateSocialGroupParent`)、
新しい親の行をこれで足す。

    AppendSocialGroupParent(social_group_id=3, parent=SocialGroupParentRow(parent_social_group_id=1, member_role="冒険者", start="1200")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import AppendedRow, appended
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.checks import check_parents
from data_access_logic.social_group.record import SocialGroupParentRow
from db.schema import SocialGroup, SocialGroupParent


class AppendSocialGroupParent(CommitEntrypoint):
    def __init__(self, social_group_id: int, parent: SocialGroupParentRow):
        self.social_group_id = social_group_id
        self.parent = parent

    def execute(self, s: Session) -> AppendedRow:
        group = common_query.get_row(s, SocialGroup, self.social_group_id)
        self.check_exists(s, SocialGroup, self.parent.parent_social_group_id, "parent_social_group_id")
        row = SocialGroupParent()
        self.parent.write_to(row)
        group.parents.append(row)
        check_parents(s, group)
        return appended(s, row)
