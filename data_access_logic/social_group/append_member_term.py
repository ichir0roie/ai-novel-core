#!/usr/bin/env python3
"""所属の役と序列の行(`social_group_member_term`)を一つ足す。今ある行には触れない。役が変わったら、前の行に `end` を付け
(`UpdateSocialGroupMemberTerm`)、新しい役の行をこれで足す。

    AppendSocialGroupMemberTerm(social_group_member_id=9, term=SocialGroupMemberTermRow(role="副長", rank=2, start="1200")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import AppendedRow, appended
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.checks import check_span
from data_access_logic.social_group.record import SocialGroupMemberTermRow
from db.schema import SocialGroupMember, SocialGroupMemberTerm


class AppendSocialGroupMemberTerm(CommitEntrypoint):
    def __init__(self, social_group_member_id: int, term: SocialGroupMemberTermRow):
        self.social_group_member_id = social_group_member_id
        self.term = term

    def execute(self, s: Session) -> AppendedRow:
        member = common_query.get_row(s, SocialGroupMember, self.social_group_member_id)
        row = SocialGroupMemberTerm(social_group_member_id=member.id)
        self.term.write_to(row)
        check_span(row, "terms")
        s.add(row)
        return appended(s, row)
