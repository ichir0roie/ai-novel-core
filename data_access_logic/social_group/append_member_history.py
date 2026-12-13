#!/usr/bin/env python3
"""所属の来歴(功・背き・処分・貸し・借り)の行を一つ足す。今ある行には触れない。知る相手を渡さなければ所属の本人だけが知る。

    AppendSocialGroupMemberHistory(social_group_member_id=9, history=SocialGroupMemberHistoryRow(
        kind="功", start="1200/04/01", description="盗賊を捕らえる")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import AppendedRow, appended, check_knowers
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupMemberHistoryRow
from db.child_lists import appended_history
from db.schema import Character, SocialGroupMember, SocialGroupMemberHistory


class AppendSocialGroupMemberHistory(CommitEntrypoint):
    def __init__(self, social_group_member_id: int, history: SocialGroupMemberHistoryRow):
        self.social_group_member_id = social_group_member_id
        self.history = history

    def execute(self, s: Session) -> AppendedRow:
        member = common_query.get_row(s, SocialGroupMember, self.social_group_member_id)
        check_knowers(s, self.history.knowers)
        row = appended_history(self.history, SocialGroupMemberHistory, owner=s.get_one(Character, member.character_id))
        row.social_group_member_id = member.id
        s.add(row)
        return appended(s, row)
