#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.orm import Session
from pydantic import BaseModel

from data_access_logic.entrypoint import ListEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupRecord
from db.schema import SocialGroup


class ListSocialGroups(ListEntrypoint):
    """群れの一覧。`story_id` を渡せばその作品から見える群れ(親の作品の群れと、章・外伝の群れも。群れは作品の上の方に
    置くことが多く、章の話から引いても当たるように)、`kind` を渡せばその種別のタグの群れだけ。"""

    def __init__(self, story_id: int | None = None, kind: str | None = None):
        self.story_id = story_id
        self.kind = kind
        self._story_ids: list[int] | None = None

    def execute(self, s: Session) -> list[BaseModel]:
        if self.story_id is not None:
            self._story_ids = sorted(set(common_query.story_path_ids(s, self.story_id))
                                     | set(common_query.descendant_story_ids(s, self.story_id)))
        return super().execute(s)

    def select(self) -> Select:
        query = select(SocialGroup)
        if self.story_id is not None:
            query = query.where(SocialGroup.story_id.in_(self._story_ids or [self.story_id]))
        if self.kind is not None:
            query = query.where(SocialGroup.kind == self.kind)
        return query.order_by(SocialGroup.id)

    def row(self, row: SocialGroup) -> SocialGroupRecord:
        return SocialGroupRecord.model_validate(row)
