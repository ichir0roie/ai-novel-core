#!/usr/bin/env python3
"""一覧・相関図を章で絞る条件。章は、選んだ作品とその子孫の作品(章・外伝)。

章を直に持つ表は作品・プロット・話だけなので、ほかの表は章のプロットからたどる。
人物は章のプロットの登場人物(名前だけ出る人物は数えない)、場所は章のプロットの場所、出来事は章のプロットの期間に重なるもの、
群れは群れの木(`/groups`)がその章で出すもの。人物・場所・群れは、章の作品にじかに付いた行も入れる(一番上の作品を選べば、その作品の行が全部出る)。
アイデアは章との結び付きを持たないので、章のある作品の木(上の作品と子孫)のものを出す。
ミーム・託宣・書き方・暦は作品とも結び付かないので、章では絞れない。
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, false, func, or_, select
from sqlalchemy.orm import Session

from data_access_logic.foreshadowing.list_foreshadowings import in_stories
from data_access_logic.query import common_query
from db.schema import (
    Base, Character, CharacterMotivation, CharacterRelation, CharacterSkill, Episode, Event, Foreshadowing, Idea, Location,
    Plot,
    PlotCharacter, SocialGroup, SocialGroupMember, SocialGroupNorm, SocialGroupTie, SocialGroupView, Story,
)

_Condition = ColumnElement[bool]


def _characters(story_ids: list[int]) -> Select[Any]:
    cast = (select(PlotCharacter.character_id).join(Plot, Plot.id == PlotCharacter.plot_id)
            .where(Plot.story_id.in_(story_ids), PlotCharacter.mentioned.is_(False)))
    return select(Character.id).where(or_(Character.story_id.in_(story_ids), Character.id.in_(cast)))


def _locations(story_ids: list[int]) -> Select[Any]:
    used = select(Plot.location_id).where(Plot.story_id.in_(story_ids), Plot.location_id.is_not(None))
    return select(Location.id).where(or_(Location.story_id.in_(story_ids), Location.id.in_(used)))


def _events(s: Session, story_ids: list[int]) -> _Condition:
    since, until = s.execute(select(func.min(Plot.start), func.max(func.coalesce(Plot.end, Plot.start)))
                             .where(Plot.story_id.in_(story_ids))).one()
    if since is None:
        return false()
    return and_(Event.time <= until, func.coalesce(Event.end, Event.time) >= since)


def _groups(s: Session, story_id: int, story_ids: list[int]) -> list[int]:
    from data_access_logic.social_group.chapter_groups import chapter_groups

    own = s.scalars(select(SocialGroup.id).where(SocialGroup.story_id.in_(story_ids))).all()
    return [*own, *(group.group_id for group in chapter_groups(s, story_id).groups)]


def _family(s: Session, story_id: int, story_ids: list[int]) -> list[int]:
    return [*common_query.story_path_ids(s, story_id), *story_ids]


_CONDITIONS: dict[type[Base], Callable[[Session, int, list[int]], _Condition]] = {
    Story: lambda s, story_id, ids: Story.id.in_(ids),
    Plot: lambda s, story_id, ids: Plot.story_id.in_(ids),
    Foreshadowing: lambda s, story_id, ids: in_stories(ids),
    Episode: lambda s, story_id, ids: Episode.plot_id.in_(select(Plot.id).where(Plot.story_id.in_(ids))),
    Character: lambda s, story_id, ids: Character.id.in_(_characters(ids)),
    CharacterRelation: lambda s, story_id, ids: and_(CharacterRelation.character_1_id.in_(_characters(ids)),
                                                     CharacterRelation.character_2_id.in_(_characters(ids))),
    CharacterSkill: lambda s, story_id, ids: CharacterSkill.character_id.in_(_characters(ids)),
    CharacterMotivation: lambda s, story_id, ids: CharacterMotivation.character_id.in_(_characters(ids)),
    Event: lambda s, story_id, ids: _events(s, ids),
    Location: lambda s, story_id, ids: Location.id.in_(_locations(ids)),
    Idea: lambda s, story_id, ids: Idea.story_id.in_(_family(s, story_id, ids)),
    SocialGroup: lambda s, story_id, ids: SocialGroup.id.in_(_groups(s, story_id, ids)),
    SocialGroupMember: lambda s, story_id, ids: SocialGroupMember.social_group_id.in_(_groups(s, story_id, ids)),
    SocialGroupNorm: lambda s, story_id, ids: SocialGroupNorm.social_group_id.in_(_groups(s, story_id, ids)),
    SocialGroupTie: lambda s, story_id, ids: and_(SocialGroupTie.social_group_1_id.in_(groups := _groups(s, story_id, ids)),
                                                  SocialGroupTie.social_group_2_id.in_(groups)),
    SocialGroupView: lambda s, story_id, ids: SocialGroupView.social_group_id.in_(_groups(s, story_id, ids)),
}


def filters_by_chapter(model: type[Base]) -> bool:
    return model in _CONDITIONS


def chapter_condition(s: Session, model: type[Base], story_id: int) -> _Condition:
    return _CONDITIONS[model](s, story_id, common_query.descendant_story_ids(s, story_id))
