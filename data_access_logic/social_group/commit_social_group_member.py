#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.social_group.form import SocialGroupMemberCreateForm
from data_access_logic.social_group.record import SocialGroupMemberRecord
from data_access_logic.social_group.writing import write_member
from db.schema import SocialGroupMember


class CommitSocialGroupMember(CommitEntrypoint):
    """人物の所属を一つ足す(人物 × 群れの一続きの所属)。役・序列は `terms`、所属を知る人物は `knowers`(本人は入れなくても知る)、功・背きなどは `histories` に入れる。"""

    def __init__(self, member: SocialGroupMemberCreateForm):
        self.member = member

    def execute(self, s: Session) -> SocialGroupMemberRecord:
        record = SocialGroupMember()
        self.member.write_to(record)
        write_member(s, record, self.member)
        s.add(record)
        self.finalize(s, record)
        return SocialGroupMemberRecord.model_validate(record)
