#!/usr/bin/env python3
from __future__ import annotations

from collections.abc import Callable, Collection
import re

from sqlalchemy import ColumnElement, Select, func, literal, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session, aliased, defer, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from data_access_logic.entrypoint import UnknownRecordError
from data_access_logic.location.models import LocationMaterial
from data_access_logic.query import dictionary_query
from data_access_logic.query.period import Period, alive_at
from db.schema import (
    Base, Character, CharacterLocation, CharacterRelation, CharacterRelationKnower, CharacterSkill, Episode, Event,
    EventCharacter, Idea, Location, Plot, Story,
)
from db.stamp import Stamp, StampError, is_stored_text, period_end

# 当事者は名前と id しか使わないので、人物の selectin の子の表(パラメータ・居場所・来歴・知る相手)は読まない
EVENT_LOAD_OPTIONS = (
    selectinload(Event.location),
    selectinload(Event.event_characters).selectinload(EventCharacter.character).lazyload("*"),
)


# ---------------------------------------------------------------- 時刻

def span(when: Stamp | str | int) -> tuple[Stamp, Stamp]:
    """表記で指した期間の始まりと最後の時刻(`"1592"` なら暦の一年)。時刻そのもの(`Stamp` か db の列の整数)なら、その時刻だけ。"""
    if isinstance(when, Stamp):
        return when, when
    text = str(when).strip()
    at = Stamp.parse(text)
    if at is None:
        raise StampError("時刻が空")
    if is_stored_text(text):
        return at, at
    depth = 1 if text.isdigit() else len(
        [part for part in re.split(r"[-/ :T]", text) if part])
    return at, period_end(at.digits[:max(1, min(depth, 6))])


def resolve_time(s: Session, when: Stamp | str | None, story: Story | None) -> tuple[Stamp, Stamp]:
    if when is not None:
        return span(when)
    latest = s.scalar(select(func.max(Plot.start)).join(Episode, Episode.plot_id == Plot.id)
                      .where(Plot.story_id == story.id)) if story else None
    if latest is not None:
        return span(latest)
    raise ValueError("時刻が決まらない(作品に時刻の決まった話が無いので time を渡す)")


def get_row[M: Base](s: Session, model: type[M], id_: int) -> M:
    row = s.get(model, id_)
    if row is None:
        raise UnknownRecordError(f"id={id_} の {model.__tablename__} が見つからない")
    return row


def latest_time_select() -> Select:
    return select(func.max(Event.time))


# ---------------------------------------------------------------- 場所の木

def _descendant_ids(s: Session, model: type[Location] | type[Story], parent_id: InstrumentedAttribute[int | None],
                    root_id: int) -> list[int]:
    """`root_id` 自身とその子孫の id。何段あるか分からないので一段ずつたどる。"""
    get_row(s, model, root_id)
    found = [root_id]
    frontier = [root_id]
    while frontier:
        frontier = [child for child in s.scalars(select(model.id).where(parent_id.in_(frontier))).all()
                    if child not in found]
        found.extend(frontier)
    return found


def descendant_location_ids(s: Session, location_id: int) -> list[int]:
    return _descendant_ids(s, Location, Location.parent_id, location_id)


# 上へたどる段の上限(親の行が輪になっていても止まるように)
_ANCESTOR_DEPTH_LIMIT = 64


def ancestor_location_ids(s: Session, location_id: int) -> list[int]:
    """`location_id` 自身とその祖先の id。近い順。一つの問いで読む(場所の行として読むと、selectin の子の行まで一段ごとに読む)。"""
    path = (select(Location.id, Location.parent_id, literal(0).label("depth"))
            .where(Location.id == location_id).cte(recursive=True))
    parent = aliased(Location)
    path = path.union_all(select(parent.id, parent.parent_id, path.c.depth + 1)
                          .where(parent.id == path.c.parent_id, path.c.depth < _ANCESTOR_DEPTH_LIMIT))
    return list(dict.fromkeys(s.scalars(select(path.c.id).order_by(path.c.depth)).all()))


def story_path_ids(s: Session, story_id: int) -> list[int]:
    """親の作品をたどった、一番上の作品からこの作品までの id。上から順"""
    path: list[int] = []
    current: int | None = story_id
    while current is not None and current not in path:
        path.append(current)
        current = get_row(s, Story, current).parent_story_id
    return list(reversed(path))


def descendant_story_ids(s: Session, story_id: int) -> list[int]:
    """この作品とその子孫(章・外伝)の id。"""
    return _descendant_ids(s, Story, Story.parent_story_id, story_id)


def world_story_ids(s: Session, story_id: int) -> list[int]:
    """作品の木(一番上の作品と、その下の章・外伝)の id。同じ世界のアイデア・プロットは、章をまたいで探す。"""
    return descendant_story_ids(s, story_path_ids(s, story_id)[0])


def idea_scope_ids(s: Session, location_id: int) -> list[int]:
    """アイデアの `location_id` は、そこから配下で効く。現在地から最上位までをたどる。"""
    get_row(s, Location, location_id)
    return [step.id for step in reversed(location_path(s, location_id))]


def location_path(s: Session, location_id: int) -> list[LocationMaterial]:
    """最上位の場所から `location_id` までの道筋。"""
    chain: list[LocationMaterial] = []
    seen: set[int] = set()
    current = s.get(Location, location_id)
    while current is not None and current.id not in seen:
        seen.add(current.id)
        chain.append(LocationMaterial.model_validate(current))
        current = s.get(Location, current.parent_id) if current.parent_id else None
    return list(reversed(chain))


def location_up(s: Session, location_id: int, levels: int) -> int:
    current = get_row(s, Location, location_id)
    for _ in range(max(0, levels)):
        if current.parent_id is None:
            break
        parent = s.get(Location, current.parent_id)
        if parent is None:
            break
        current = parent
    return current.id


# ---------------------------------------------------------------- 場所

def locations_select(kind: str | None = None) -> Select:
    query = select(Location)
    if kind is not None:
        query = query.where(Location.kind == kind)
    return query.order_by(Location.id.asc())


def planets_select() -> Select:
    return select(Location).where(Location.kind == "星").order_by(Location.id.asc())


def locations_on_planet_select(planet_id: int, include_detail: bool) -> Select:
    query = (
        select(Location)
        .where(Location.location_planet == planet_id)
        .where(Location.location_longitude.is_not(None))
        .where(Location.location_latitude.is_not(None))
    )
    if not include_detail:
        query = query.where(Location.map_detail.is_(False))
    return query.order_by(Location.id.asc())


def mapped_locations_select() -> Select:
    """星の上にあって、経緯度か輪郭(polygon)を持つ、詳細でない場所。全部の星の分を一度に引く"""
    return (
        select(Location)
        .where(Location.location_planet.is_not(None))
        .where(Location.map_detail.is_(False))
        .where(or_(Location.location_longitude.is_not(None) & Location.location_latitude.is_not(None),
                   Location.polygon.is_not(None)))
        .order_by(Location.id.asc())
    )


# ---------------------------------------------------------------- 出来事

def events_at_select(when: Stamp | str, location_ids: Collection[int] | None = None, limit: int | None = None) -> Select:
    since, until = span(when)
    query = (select(Event)
             .options(*EVENT_LOAD_OPTIONS)
             .where(Event.time.between(since, until)))
    if location_ids is not None:
        query = query.where(Event.location_id.in_(list(location_ids)))
    query = query.order_by(Event.time.desc(), Event.id.desc())
    if limit:
        query = query.limit(limit)
    return query


def _events_where(condition: ColumnElement[bool], until: Stamp | str | None, limit: int | None) -> Select:
    query = select(Event).options(*EVENT_LOAD_OPTIONS).where(condition)
    if until is not None:
        query = query.where(Event.time <= span(until)[1])
    query = query.order_by(Event.time.desc(), Event.id.desc())
    if limit:
        query = query.limit(limit)
    return query


def events_of_location_select(location_id: int, until: Stamp | str | None = None, limit: int | None = 5) -> Select:
    return _events_where(Event.location_id == location_id, until, limit)


def events_of_character_select(character_id: int, until: Stamp | str | None = None, limit: int | None = 5) -> Select:
    return _events_where(
        Event.event_characters.any(EventCharacter.character_id == character_id), until, limit)


def events_under_select(event_id: int, until: Stamp | str | None = None, limit: int | None = 5) -> Select:
    return _events_where(Event.parent_event_id == event_id, until, limit)


def events_select() -> Select:
    return (select(Event)
            .options(*EVENT_LOAD_OPTIONS)
            .order_by(Event.time.desc(), Event.id.desc()))


def open_events_select(location_ids: Collection[int], until: Stamp) -> Select:
    return (select(Event)
            .options(*EVENT_LOAD_OPTIONS)
            .where(Event.location_id.in_(list(location_ids)),
                   Event.time <= until,
                   or_(Event.end.is_(None), Event.end > until),
                   ~Event.event_characters.any())
            .order_by(Event.time.desc(), Event.id.desc()))


# ---------------------------------------------------------------- 人物

def character_location_select(character_id: int, until: Stamp) -> Select:
    return (select(CharacterLocation)
            .options(selectinload(CharacterLocation.location))
            .where(CharacterLocation.character_id == character_id, alive_at(CharacterLocation, until))
            .order_by(CharacterLocation.start.desc().nulls_last(), CharacterLocation.id.desc())
            .execution_options(populate_existing=True))


def resident_character_ids_select(location_ids: Collection[int], until: Stamp) -> Select:
    return (select(CharacterLocation.character_id).distinct()
            .where(CharacterLocation.location_id.in_(list(location_ids)), alive_at(CharacterLocation, until))
            # DISTINCT の並びは db 次第(PostgreSQL は崩れる)なので、id の順に決める
            .order_by(CharacterLocation.character_id))


def resident_names_select(location_ids: Collection[int], until: Stamp) -> Select:
    return (select(Character.name).distinct()
            .join(CharacterLocation, CharacterLocation.character_id == Character.id)
            .where(CharacterLocation.location_id.in_(list(location_ids)), alive_at(CharacterLocation, until),
                   Character.name.is_not(None))
            .order_by(Character.name))


def character_names_select() -> Select:
    return select(Character.name).distinct().where(Character.name.is_not(None)).order_by(Character.name)


def character_select(character_id: int) -> Select:
    return select(Character).where(Character.id == character_id)


def characters_select() -> Select:
    return (select(Character)
            .options(selectinload(Character.locations))
            .order_by(Character.id.asc()))


# ---------------------------------------------------------------- 作品

def stories_select() -> Select:
    return select(Story).order_by(Story.display_order.asc().nulls_last(), Story.id)


def story_location_id(s: Session, story_id: int, until: Stamp) -> int | None:
    """作品の立つ場所。時刻 `until` までで、場所の決まった一番後の話の場所(無ければ None)。"""
    return s.scalar(select(Plot.location_id).join(Episode, Episode.plot_id == Plot.id)
                    .where(Episode.story_id == story_id, Plot.location_id.is_not(None), Episode.start <= until)
                    .order_by(Episode.start.desc(), Episode.id.desc()).limit(1))


def episode_order() -> tuple:
    """作品の中の話の並び。start の順で、start の無い話は後ろに id 順"""
    return (Episode.start.asc().nulls_last(), Episode.id.asc())


def without_episode_texts() -> tuple[ORMOption, ...]:
    """題・時刻・字数だけを使う所で、話の本文・指示とプロットの文を運ばない。"""
    return (defer(Episode.main_text), defer(Episode.instruction), selectinload(Episode.plot).defer(Plot.text))


def story_episodes_select(story_id: int) -> Select:
    return (select(Episode)
            .where(Episode.story_id == story_id)
            .options(*without_episode_texts())
            .order_by(*episode_order()))


def story_episode_titles_select(story_id: int) -> Select:
    """作品の話の id・時刻・題だけを、`episode_order` の並びで引く。"""
    return (select(Episode.id, Plot.start, Plot.name.label("title"))
            .join(Plot, Episode.plot_id == Plot.id)
            .where(Plot.story_id == story_id)
            .order_by(Plot.start.asc().nulls_last(), Episode.id.asc()))


def episodes_select(story_id: int, count: int = 10, before: Stamp | str | None = None) -> Select:
    """新しい順に `limit` するので新しい順のまま返す(呼ぶ側で `reversed()` する)。
    `before` を渡せば、start がそれより前の話だけ(start の無い話は外れる)。"""
    query = select(Episode).where(Episode.story_id == story_id)
    if before is not None:
        query = query.where(Episode.start < Stamp.parse(before))
    return query.order_by(Episode.start.desc().nulls_first(), Episode.id.desc()).limit(count)


# ---------------------------------------------------------------- 断面

def ideas_select(location_ids: Collection[int] | None, time: Stamp | None = None) -> Select:
    return (select(Idea)
            .where(dictionary_query.idea_in_scope(location_ids, time))
            .order_by(Idea.id))


def relation_known_by(viewer_id: int, time: Stamp) -> ColumnElement[bool]:
    """`viewer_id` の人物が `time` に知っている関係の行。自分から見た行(`character_1`)と、知る相手に入っていて、
    知った時刻が `time` までの行。知った時刻が空の行は、いつ知ったか決まっていないので知らないものとする。"""
    return or_(CharacterRelation.character_1_id == viewer_id,
               CharacterRelation.knowers.any((CharacterRelationKnower.knower_id == viewer_id)
                                             & CharacterRelationKnower.start.is_not(None)
                                             & (CharacterRelationKnower.start <= time)))


def character_relations_at_select(
    character_ids: Collection[int], time: Stamp, period: Callable[[Period, Stamp], ColumnElement[bool]] = alive_at,
    viewer_id: int | None = None,
) -> Select[CharacterRelation]:
    """`character_ids` のどれかが片側にいて、`time` に続いている(`period` に当たる)関係を、両側の人物と来歴ごと読む。
    `viewer_id` を渡せば、その人物が知っている行(`relation_known_by`)だけにする(人物役の材料)。"""
    query = (select(CharacterRelation)
             # 両側の人物は id と名前しか使わない。人物ごと読むと、来歴と知る相手まで引いて遅い
             .options(selectinload(CharacterRelation.character_1).load_only(Character.id, Character.name).lazyload("*"),
                      selectinload(CharacterRelation.character_2).load_only(Character.id, Character.name).lazyload("*"))
             .where(or_(CharacterRelation.character_1_id.in_(character_ids),
                        CharacterRelation.character_2_id.in_(character_ids)),
                    period(CharacterRelation, time)))
    if viewer_id is not None:
        query = query.where(relation_known_by(viewer_id, time))
    return query.order_by(CharacterRelation.id).execution_options(populate_existing=True)


def character_skills_select(character_id: int) -> Select[CharacterSkill]:
    return (select(CharacterSkill)
            .where(CharacterSkill.character_id == character_id)
            .order_by(CharacterSkill.id)
            .execution_options(populate_existing=True))


def character_relations_select(character_id: int | None = None) -> Select:
    query = select(CharacterRelation)
    if character_id is not None:
        query = query.where(or_(CharacterRelation.character_1_id == character_id,
                                CharacterRelation.character_2_id == character_id))
    return query.order_by(CharacterRelation.id)
