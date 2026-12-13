#!/usr/bin/env python3
"""所属の役と序列の行を一つ、id で指して直す。渡した欄だけを直し、同じ所属のほかの行には触れない。
行の id は所属の `terms` の各行の `id` で読む。

    UpdateSocialGroupMemberTerm(social_group_member_term_id=11, term=SocialGroupMemberTermChange(end="1210/03/01")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.checks import check_span
from data_access_logic.social_group.form import SocialGroupMemberTermChange
from data_access_logic.social_group.record import SocialGroupMemberTermRow
from db.schema import SocialGroupMemberTerm


class UpdateSocialGroupMemberTerm(CommitEntrypoint):
    def __init__(self, social_group_member_term_id: int, term: SocialGroupMemberTermChange):
        self.social_group_member_term_id = social_group_member_term_id
        self.term = term

    def execute(self, s: Session) -> SocialGroupMemberTermRow:
        row = common_query.get_row(s, SocialGroupMemberTerm, self.social_group_member_term_id)
        self.term.write_changes_to(row)
        check_span(row, "terms")
        self.finalize(s, row)
        return SocialGroupMemberTermRow.model_validate(row)
