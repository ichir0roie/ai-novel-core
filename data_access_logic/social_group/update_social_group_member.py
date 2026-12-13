#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.checks import open_bindings
from data_access_logic.social_group.form import SocialGroupMemberUpdateForm
from data_access_logic.social_group.record import SocialGroupMemberRecord
from data_access_logic.social_group.writing import write_member
from db.schema import SocialGroupMember


class UpdateSocialGroupMember(CommitEntrypoint):
    """所属を直す。渡した欄だけを直し、`terms`・`knowers`・`histories` は渡せばまるごと置き換える(一行だけなら
    `AppendSocialGroupMemberTerm`・`UpdateSocialGroupMemberHistory`・`AddKnower` などの行ごとの入口)。`end` が付いていれば、その人物がまだ縛られているこの群れのルールの結びを `open_bindings` で返す(抜けても縛られるなら残し、解けるなら閉じる)。"""

    def __init__(self, member: SocialGroupMemberUpdateForm):
        self.member = member

    def execute(self, s: Session) -> SocialGroupMemberRecord:
        record = common_query.get_row(s, SocialGroupMember, self.member.id)
        self.member.write_changes_to(record)
        write_member(s, record, self.member)
        self.finalize(s, record)
        return SocialGroupMemberRecord.model_validate(record).model_copy(update={"open_bindings": open_bindings(s, record)})
