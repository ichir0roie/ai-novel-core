#!/usr/bin/env python3
"""出来事の当事者(`event_character`)の行。"""
from __future__ import annotations

from db.schema import Event, EventCharacter


def kept_characters(record: Event, character_ids: list[int]) -> list[EventCharacter]:
    """当事者を `character_ids` にした行の並び。残る人物の行は使い回し(id と出自を変えない)、外れた人物の行は並びから落ちて消える。"""
    kept = {row.character_id: row for row in record.event_characters}
    return [kept.pop(character_id, None) or EventCharacter(character_id=character_id)
            for character_id in dict.fromkeys(character_ids)]
