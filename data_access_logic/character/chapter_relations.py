#!/usr/bin/env python3
"""章ごとの人物相関の元データ。GUI の画面(`/chapter_relations`)が、組織ごとに束ねて描く。

組織は種別が組織・国などの人物の行(`NON_PERSON_KINDS` のうち物でないもの)で持ち、所属と役割は人物と組織の関係の行で持つ。
役割は、組織から見た人物の関係の名前(組織 → 人物の行)を先に使い、無ければ人物から見た組織の関係の名前を使う。
組織どうしは、片方からだけの関係を下の組織 → 上の組織の所属と読み、両方から関係のあるものは所属にしない。
章の期間(章のプロットの時刻の幅)に効いている関係だけを使う。
"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.character.relation_graph import Relation, RelationCharacter, relation_character_of, relation_of
from data_access_logic.constants import NON_PERSON_KINDS
from data_access_logic.material import Timestamp
from data_access_logic.query import common_query
from db.schema import Character, CharacterRelation, Plot, PlotCharacter, Story
from db.stamp import Stamp

# 人を束ねる対象の種別(物は人を束ねない)
GROUP_KINDS = tuple(kind for kind in NON_PERSON_KINDS if kind != "物")


class ChapterName(BaseModel):
    id: int
    name: str


class ChapterCharacter(RelationCharacter):
    # 章のプロットに登場人物として出るか(名前だけ出る人物は false で mentioned が true)
    appears: bool
    mentioned: bool


class GroupMember(BaseModel):
    character_id: int
    # 組織の中での役割(関係の名前)。組織から見た関係を先に使う
    role: str | None
    # 役割を読んだ関係の行
    relation_id: int


class Group(BaseModel):
    group_id: int
    members: list[GroupMember]


class ChapterRelations(BaseModel):
    chapter: ChapterName
    # 同じ親の章(章の切り替えに使う)。親が無ければこの作品だけ
    chapters: list[ChapterName]
    # 章のプロットの時刻の幅。プロットに時刻が無ければ空(期間で絞らない)
    start: Timestamp | None
    end: Timestamp | None
    characters: list[ChapterCharacter]
    groups: list[Group]
    # 出す人物どうしの関係(組織との関係は groups に入れ、ここには入れない)
    relations: list[Relation]


def _active(relation: CharacterRelation, start: Stamp | None, end: Stamp | None) -> bool:
    return ((start is None or relation.end is None or relation.end > start)
            and (end is None or relation.start is None or relation.start <= end))


def _siblings(s: Session, story: Story) -> list[ChapterName]:
    if story.parent_story_id is None:
        return [ChapterName(id=story.id, name=story.name)]
    rows = s.scalars(select(Story).where(Story.parent_story_id == story.parent_story_id)
                     .order_by(Story.display_order.asc().nulls_last(), Story.id)).all()
    return [ChapterName(id=row.id, name=row.name) for row in rows]


def chapter_relations(s: Session, story_id: int) -> ChapterRelations:
    story = common_query.get_row(s, Story, story_id)
    plots = s.scalars(select(Plot).where(Plot.story_id == story.id)).all()
    times = [time for plot in plots for time in (plot.start, plot.end) if time is not None]
    start, end = (min(times), max(times)) if times else (None, None)

    cast: dict[int, bool] = {}
    for row in s.scalars(select(PlotCharacter).where(PlotCharacter.plot_id.in_([plot.id for plot in plots]))).all():
        # 一度でも登場していれば、名前だけ出る扱いにしない
        cast[row.character_id] = cast.get(row.character_id, True) and row.mentioned

    relations = [relation for relation in s.scalars(select(CharacterRelation).order_by(CharacterRelation.id)).all()
                 if _active(relation, start, end)]
    group_ids = set(s.scalars(select(Character.id).where(Character.kind.in_(GROUP_KINDS))).all())

    # 組織どうしは、片方からだけの関係を、character_1 が character_2 に属する(下の組織から上の組織への)関係と読む。
    # 両方から関係のある組織どうし(張り合う組織など)は、所属でない
    pairs = {(relation.character_1_id, relation.character_2_id) for relation in relations}
    # 組織 → 人物の関係を先に入れ、人物 → 組織の関係は役割の無い所だけを埋める
    members: dict[int, dict[int, GroupMember]] = {}
    for relation in sorted(relations, key=lambda r: r.character_1_id not in group_ids):
        if relation.character_1_id in group_ids and relation.character_2_id in group_ids:
            if (relation.character_2_id, relation.character_1_id) in pairs:
                continue
            group_id, member_id = relation.character_2_id, relation.character_1_id
        elif relation.character_1_id in group_ids:
            group_id, member_id = relation.character_1_id, relation.character_2_id
        elif relation.character_2_id in group_ids:
            group_id, member_id = relation.character_2_id, relation.character_1_id
        else:
            continue
        members.setdefault(group_id, {}).setdefault(
            member_id, GroupMember(character_id=member_id, role=relation.relation, relation_id=relation.id))

    # 章の人物が一人でも属する組織だけを出す(組織の中の組織は、上の組織に属する一人として数える)
    shown = {group_id: group for group_id, group in members.items()
             if any(member_id in cast for member_id in group) or group_id in cast}
    character_ids = set(cast) | set(shown) | {member_id for group in shown.values() for member_id in group}
    characters = s.scalars(select(Character).where(Character.id.in_(character_ids)).order_by(Character.id)).all()
    people = character_ids - group_ids
    return ChapterRelations(
        chapter=ChapterName(id=story.id, name=story.name), chapters=_siblings(s, story), start=start, end=end,
        characters=[ChapterCharacter(**relation_character_of(character).model_dump(), appears=cast.get(character.id) is False,
                                     mentioned=cast.get(character.id) is True)
                    for character in characters],
        groups=[Group(group_id=group_id, members=list(group.values())) for group_id, group in sorted(shown.items())],
        relations=[relation_of(relation) for relation in relations
                   if relation.character_1_id in people and relation.character_2_id in people
                   and relation.character_1_id not in group_ids and relation.character_2_id not in group_ids])

