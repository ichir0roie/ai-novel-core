#!/usr/bin/env python3
"""出来事から当事者を外す(人物そのものは消さない)。渡さなかった当事者には触れない。当事者でない人物は飛ばす。
返すのは外したあとの出来事。

    UnlinkEventCharacters(event_id=300, character_ids=[9]).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session, selectinload

from data_access_logic.entrypoint import CommitEntrypoint, record_of, reloaded
from data_access_logic.event.record import EventRecord
from data_access_logic.query import common_query
from db.schema import Event


class UnlinkEventCharacters(CommitEntrypoint):
    def __init__(self, event_id: int, character_ids: list[int]):
        self.event_id = event_id
        self.character_ids = character_ids

    def execute(self, s: Session) -> EventRecord:
        record = reloaded(s, common_query.get_row(s, Event, self.event_id), selectinload(Event.event_characters))
        record.event_characters = [row for row in record.event_characters if row.character_id not in self.character_ids]
        s.flush()
        return record_of(s, EventRecord, record)
