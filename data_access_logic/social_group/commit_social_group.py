#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.social_group.checks import close_with_group
from data_access_logic.social_group.form import SocialGroupCreateForm
from data_access_logic.social_group.record import SocialGroupRecord
from data_access_logic.social_group.writing import write_group
from db.schema import SocialGroup


class CommitSocialGroup(CommitEntrypoint):
    """群れを一つ足す。上の群れ(`parents`)と来歴(`histories`)も一緒に足せる。輪・同じ親との期間の重なり・領分の期間の重なりは止める。
    `end` を付けて足すと、一緒に渡した上の群れの行のうち、その時刻より後まで続く行も同じ時刻で閉じ、`closed` で返す。"""

    def __init__(self, group: SocialGroupCreateForm):
        self.group = group

    def execute(self, s: Session) -> SocialGroupRecord:
        record = SocialGroup()
        self.group.write_to(record)
        write_group(s, record, self.group)
        s.add(record)
        self.finalize(s, record)
        closed = close_with_group(s, record)
        s.flush()
        return SocialGroupRecord.model_validate(record).model_copy(update={"closed": closed})
