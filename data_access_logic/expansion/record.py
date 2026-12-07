from datetime import datetime
from typing import ClassVar

from pydantic import BaseModel
from sqlalchemy.orm import selectinload

from data_access_logic.material import Material, Timestamp
from db.schema import Expansion


class ExpansionRecord(Material):
    id: int
    mode: str
    prompt: str
    story_id: int | None = None
    actor_id: int | None = None
    time: Timestamp | None = None
    location_id: int | None = None
    status: str
    summary: str
    created_at: datetime


class ExpansionEventRecord(Material):
    id: int
    name: str
    time: Timestamp | None = None


class ExpansionDetail(ExpansionRecord):
    LOAD_OPTIONS: ClassVar[tuple] = (selectinload(Expansion.events),)

    # この展開で足した出来事
    events: list[ExpansionEventRecord]


class DeletedDay(BaseModel):
    expansion_id: int
    actor_id: int | None
    # 消した出来事(子の出来事を含む)
    event_ids: list[int]
    # 消した一時間ごとの行動と、一日の記録の行の数
    actions: int
    days: int
