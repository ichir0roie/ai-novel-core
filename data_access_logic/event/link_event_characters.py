#!/usr/bin/env python3
"""出来事に当事者を足す。今の当事者には触れない(`UpdateEvent` のように今の当事者もまるごと渡さなくてよい)。もう当事者の人物は飛ばす。
要約は本文だけから作るので、AI は回さない。返すのは足したあとの出来事。

    LinkEventCharacters(event_id=300, character_ids=[5, 9]).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session, selectinload

from data_access_logic.entrypoint import CommitEntrypoint, record_of, reloaded
from data_access_logic.event.record import EventRecord
from data_access_logic.event.cast import kept_characters
from data_access_logic.query import common_query
from db.schema import Character, Event


class LinkEventCharacters(CommitEntrypoint):
    def __init__(self, event_id: int, character_ids: list[int]):
        self.event_id = event_id
        self.character_ids = character_ids

    def execute(self, s: Session) -> EventRecord:
        record = reloaded(s, common_query.get_row(s, Event, self.event_id), selectinload(Event.event_characters))
        for character_id in self.character_ids:
            self.check_exists(s, Character, character_id, "character_ids")
        record.event_characters = kept_characters(
            record, [*(row.character_id for row in record.event_characters), *self.character_ids])
        s.flush()
        return record_of(s, EventRecord, record)
