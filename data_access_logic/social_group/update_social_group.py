#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.checks import close_with_group
from data_access_logic.social_group.form import SocialGroupUpdateForm
from data_access_logic.social_group.record import SocialGroupRecord
from data_access_logic.social_group.writing import write_group
from db.schema import SocialGroup


class UpdateSocialGroup(CommitEntrypoint):
    """群れを直す。渡した欄だけを直し、`parents`・`histories` は渡せばまるごと置き換える(一行だけなら `AppendSocialGroupParent`・
    `UpdateSocialGroupHistory` などの行ごとの入口)。
    `end`(なくなった時刻)を付ける・早めると、その群れの上下・所属・ルール・線・見方の行のうち、その時刻より後まで続く行も
    同じ時刻で閉じ、`closed` で返す。"""

    def __init__(self, group: SocialGroupUpdateForm):
        self.group = group

    def execute(self, s: Session) -> SocialGroupRecord:
        record = common_query.get_row(s, SocialGroup, self.group.id)
        before = record.end
        self.group.write_changes_to(record)
        write_group(s, record, self.group)
        self.finalize(s, record)
        closed = close_with_group(s, record) if record.end is not None and record.end != before else []
        s.flush()
        return SocialGroupRecord.model_validate(record).model_copy(update={"closed": closed})
