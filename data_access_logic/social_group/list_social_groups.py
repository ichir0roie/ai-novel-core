#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import Select, select

from data_access_logic.entrypoint import ListEntrypoint
from data_access_logic.social_group.record import SocialGroupRecord
from db.schema import SocialGroup


class ListSocialGroups(ListEntrypoint):
    """群れの一覧。`story_id` を渡せばその作品の群れ、`kind` を渡せばその種別のタグの群れだけ。"""

    def __init__(self, story_id: int | None = None, kind: str | None = None):
        self.story_id = story_id
        self.kind = kind

    def select(self) -> Select:
        query = select(SocialGroup)
        if self.story_id is not None:
            query = query.where(SocialGroup.story_id == self.story_id)
        if self.kind is not None:
            query = query.where(SocialGroup.kind == self.kind)
        return query.order_by(SocialGroup.id)

    def row(self, row: SocialGroup) -> SocialGroupRecord:
        return SocialGroupRecord.model_validate(row)
