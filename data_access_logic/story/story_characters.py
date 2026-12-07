#!/usr/bin/env python3
"""作品に出てくる人物(話の登場人物を選ぶ画面の候補)。
章ごとに数えると、足したばかりの章で候補が空になるので、一番上の作品とその子孫(章・外伝)をまとめて数える。
出来事は作品に結ばないので、作品の話の期間に重なる出来事の当事者を数える。
"""
from __future__ import annotations

from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from data_access_logic.query import common_query
from db.schema import Episode, Event, EventCharacter, Plot, PlotCharacter


def story_character_ids(s: Session, story_id: int) -> list[int]:
    """作品のプロットの登場人物と、話の期間の出来事の当事者。出てくる回数(プロットと出来事の数)の多い順、同じ回数は id の順"""
    story_ids = common_query.descendant_story_ids(s, common_query.story_path_ids(s, story_id)[0])
    counts = Counter(s.scalars(
        select(PlotCharacter.character_id).join(Plot, Plot.id == PlotCharacter.plot_id)
        .where(Plot.story_id.in_(story_ids), PlotCharacter.mentioned.is_(False))).all())
    since, until = s.execute(
        select(func.min(Plot.start), func.max(func.coalesce(Plot.end, Plot.start))).join(Episode, Episode.plot_id == Plot.id)
        .where(Plot.story_id.in_(story_ids))).one()
    if since is not None and until is not None:
        counts.update(s.scalars(
            select(EventCharacter.character_id).join(Event, Event.id == EventCharacter.event_id)
            .where(Event.time <= until, func.coalesce(Event.end, Event.time) >= since)).all())
    return sorted(counts, key=lambda character_id: (-counts[character_id], character_id))
