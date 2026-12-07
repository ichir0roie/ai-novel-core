#!/usr/bin/env python3
"""人物モードの一日(展開一つ)を消して、同じ日を動かし直せるようにする。

展開に結ばれた出来事(子の出来事ごと)・一時間ごとの行動(`event_action`)・一日の記録(`character_day`)と、展開の行を消す。
一日の記録の段で足した来歴・関係・アイデア・住まいの移動・モチベーションの増減は、どの展開で足したかを持たないので残る。
前の日の出来事を延ばして続けた日なら、延ばした所(終わり・本文)も残る。

    DeleteDay(expansion_id=12).show()
"""
from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.event.delete_event import DeleteEvent
from data_access_logic.expansion.record import DeletedDay
from data_access_logic.query import common_query
from db.schema import CharacterDay, Event, EventAction, Expansion, ExpansionMode


def _descendants(s: Session, event_ids: list[int]) -> list[int]:
    found: list[int] = []
    frontier = event_ids
    while frontier:
        frontier = list(s.scalars(select(Event.id).where(Event.parent_event_id.in_(frontier))).all())
        found += frontier
    return found


class DeleteDay(CommitEntrypoint):
    def __init__(self, expansion_id: int):
        self.expansion_id = expansion_id

    def execute(self, s: Session) -> DeletedDay:
        expansion = common_query.get_row(s, Expansion, self.expansion_id)
        if expansion.mode != ExpansionMode.CHARACTER:
            raise ValueError(f"expansion id={expansion.id} は人物モードの一日でない(mode={expansion.mode})")
        # 後の日は前の日の記録(眠り・満ち足り方・行動量)を土台に動いているので、後の日から消す
        last = s.scalar(select(func.max(EventAction.time)).where(EventAction.expansion_id == expansion.id))
        if last is not None and expansion.actor_id is not None:
            later = s.scalar(select(func.min(EventAction.time)).where(
                EventAction.character_id == expansion.actor_id, EventAction.time > last,
                EventAction.expansion_id != expansion.id))
            if later is not None:
                raise ValueError(f"expansion id={expansion.id} の人物には、{later} からの後の日の行動がある。後の日から消す")

        roots = list(s.scalars(select(Event.id).where(Event.expansion_id == expansion.id)).all())
        event_ids = [*roots, *_descendants(s, roots)]
        others = s.scalars(select(Event.id).where(Event.id.in_(event_ids), Event.expansion_id.is_distinct_from(expansion.id))).all()
        if others:
            raise ValueError(f"この一日の出来事の下に、ほかで足した出来事 {list(others)} がある。先にそちらを外す")
        cited = s.scalars(select(EventAction.id).where(
            EventAction.fixed_event_id.in_(event_ids), EventAction.expansion_id.is_distinct_from(expansion.id))).all()
        if cited:
            raise ValueError(f"この一日の出来事を、ほかの行動 {list(cited)} が予定として指している")

        actions = s.scalar(select(func.count()).where(EventAction.expansion_id == expansion.id)) or 0
        days = s.scalar(select(func.count()).where(CharacterDay.expansion_id == expansion.id)) or 0
        s.execute(delete(EventAction).where(EventAction.expansion_id == expansion.id))
        s.execute(delete(CharacterDay).where(CharacterDay.expansion_id == expansion.id))
        for event_id in roots:
            # 親の出来事を消すと子も一緒に消えるので、もう無いものは飛ばす
            if s.scalar(select(Event.id).where(Event.id == event_id)) is not None:
                DeleteEvent(event_id, with_children=True).execute(s)
        deleted = DeletedDay(expansion_id=expansion.id, actor_id=expansion.actor_id, event_ids=event_ids,
                             actions=actions, days=days)
        s.delete(expansion)
        return deleted
