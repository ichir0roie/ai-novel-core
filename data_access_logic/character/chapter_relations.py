#!/usr/bin/env python3
"""章ごとの人物相関の元データ。GUI の画面(`/chapter_relations`)が、群れごとに束ねて描く。

群れは `social_group`、所属は人物の所属の行(`social_group_member`)で、役は所属の役の行(`terms`)の名前。
章の人物がじかに所属している群れを出し、上の群れ(`social_group_parent`)の名前を見出しに添える。
章の期間(章のプロットの時刻の幅)に効いている所属・役・上下・関係だけを使う。群れは作品の木の一番上の作品にあるので、
章から上の作品までたどって絞る。
"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.character.relation_graph import Relation, RelationCharacter, relation_character_of, relation_of
from data_access_logic.material import Timestamp
from data_access_logic.query import common_query
from db.schema import (
    CHARACTER_KIND_PERSON, Character, CharacterRelation, Plot, PlotCharacter, SocialGroup, SocialGroupMember,
    SocialGroupParent, Story,
)
from db.stamp import Stamp


class ChapterName(BaseModel):
    id: int
    name: str


class ChapterCharacter(RelationCharacter):
    # 章のプロットに登場人物として出るか(名前だけ出る人物は false で mentioned が true)
    appears: bool
    mentioned: bool


class GroupMember(BaseModel):
    character_id: int
    # 章の期間に就いていた役(役の行の名前。いくつもあれば「・」でつなぐ)
    role: str | None
    # 所属の行
    member_id: int


class Group(BaseModel):
    group_id: int
    name: str
    kind: str
    link: str
    # 章の期間に属していた上の群れの名前
    parents: list[str]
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
    # 出す人物どうしの関係
    relations: list[Relation]


def _active(row, start: Stamp | None, end: Stamp | None) -> bool:
    return ((start is None or row.end is None or row.end > start)
            and (end is None or row.start is None or row.start <= end))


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

    groups = {group.id: group for group in s.scalars(select(SocialGroup).where(
        SocialGroup.story_id.in_(common_query.story_path_ids(s, story.id)))).all() if _active(group, start, end)}
    members = [member for member in s.scalars(select(SocialGroupMember).where(
        SocialGroupMember.social_group_id.in_(list(groups))).order_by(SocialGroupMember.id)).all()
        if _active(member, start, end)]
    # 章の人物が一人でもじかに属する群れだけを出す
    shown = {member.social_group_id for member in members if member.character_id in cast}
    parents: dict[int, list[str]] = {}
    for edge in s.scalars(select(SocialGroupParent).where(SocialGroupParent.social_group_id.in_(list(shown)))
                          .order_by(SocialGroupParent.id)).all():
        parent = groups.get(edge.parent_social_group_id) or s.get(SocialGroup, edge.parent_social_group_id)
        if parent is not None and _active(edge, start, end):
            parents.setdefault(edge.social_group_id, []).append(parent.name)

    character_ids = set(cast) | {member.character_id for member in members if member.social_group_id in shown}
    characters = s.scalars(select(Character).where(Character.id.in_(character_ids)).order_by(Character.id)).all()
    people = {character.id for character in characters if character.kind == CHARACTER_KIND_PERSON}
    relations = [relation for relation in s.scalars(select(CharacterRelation).where(
        CharacterRelation.character_1_id.in_(people), CharacterRelation.character_2_id.in_(people))
        .order_by(CharacterRelation.id)).all() if _active(relation, start, end)]
    return ChapterRelations(
        chapter=ChapterName(id=story.id, name=story.name), chapters=_siblings(s, story), start=start, end=end,
        characters=[ChapterCharacter(**relation_character_of(character).model_dump(), appears=cast.get(character.id) is False,
                                     mentioned=cast.get(character.id) is True)
                    for character in characters],
        groups=[Group(group_id=group_id, name=groups[group_id].name, kind=groups[group_id].kind,
                      link=f"/tables/social_group/{group_id}", parents=parents.get(group_id, []),
                      members=[GroupMember(character_id=member.character_id, member_id=member.id,
                                           role="・".join(dict.fromkeys(term.role for term in member.terms
                                                                         if _active(term, start, end))) or None)
                               for member in members if member.social_group_id == group_id])
                for group_id in sorted(shown)],
        relations=[relation_of(relation) for relation in relations])
