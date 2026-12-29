#!/usr/bin/env python3
"""章ごとの群れの木の元データ。GUI の画面(`/groups`)が、一番上の群れから下へ札を並べて矢印で結ぶ。

群れは `social_group`、所属は人物の所属の行(`social_group_member`)で、役は所属の役の行(`terms`)の名前。
章の人物がじかに所属している群れと、その上の群れ(`social_group_parent`)を一番上までたどって出す。
どの群れにも属さない章の人物は出さない。
章の作品にじかに置いた群れ(その章だけの組織)は、章の人物がまだいなくても同じに出す。
出した群れと、群れどうしの線(`social_group_tie`)か上下でじかにつながる群れも、その上の群れまで含めて関連の群れ
(`related`)として出す(画面は薄く出す)。章の人物のいない組織でも、出ている組織から何がつながっているかを見せるため。
章の期間(章のプロットの時刻の幅)に効いている所属・役・上下だけを使う。群れは章か、その上の作品にあるので、
章から上の作品までたどって絞る。章のプロットには、子孫の作品(章・外伝)のプロットも入れる。
"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.character.relation_graph import RelationCharacter, relation_character_of
from data_access_logic.material import Timestamp
from data_access_logic.query import common_query
from db.schema import (
    Character, Plot, PlotCharacter, SocialGroup, SocialGroupMember, SocialGroupParent, SocialGroupTie, Story,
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
    # 章の期間の序列(役の行の rank の一番上。1 が頭)。空なら序列の外
    rank: int | None
    # 所属の行
    member_id: int


class GroupParent(BaseModel):
    parent_group_id: int
    # 下の群れの成員が、上の群れで持つ役
    member_role: str | None


class GroupTie(BaseModel):
    # 線の行
    tie_id: int
    # 線の相手の群れ(出す群れの中のものだけ)
    group_id: int
    relation: str
    # 味方・中立・敵。線の行の social_group_1 から見た向き
    stance: str
    # この群れが線の行の social_group_1 か(stance がこの群れから見た向きか)
    own: bool


class Group(BaseModel):
    group_id: int
    name: str
    kind: str
    link: str
    # 章の人物がどの道でも属さず、出した群れと線・上下でつながるので出す群れ
    related: bool
    # 章の期間に続いている、ほかの出す群れとの線
    ties: list[GroupTie]
    # 章の期間に属していた上の群れ(出す群れの中のものだけ。無ければ木の一番上)
    parents: list[GroupParent]
    members: list[GroupMember]


class ChapterGroups(BaseModel):
    chapter: ChapterName
    # 同じ親の章(章の切り替えに使う)。親が無ければこの作品だけ
    chapters: list[ChapterName]
    # 章のプロットの時刻の幅。プロットに時刻が無ければ空(期間で絞らない)
    start: Timestamp | None
    end: Timestamp | None
    characters: list[ChapterCharacter]
    groups: list[Group]


def _active(row, start: Stamp | None, end: Stamp | None) -> bool:
    return ((start is None or row.end is None or row.end > start)
            and (end is None or row.start is None or row.start <= end))


def _siblings(s: Session, story: Story) -> list[ChapterName]:
    if story.parent_story_id is None:
        return [ChapterName(id=story.id, name=story.name)]
    rows = s.scalars(select(Story).where(Story.parent_story_id == story.parent_story_id)
                     .order_by(Story.display_order.asc().nulls_last(), Story.id)).all()
    return [ChapterName(id=row.id, name=row.name) for row in rows]


def _member_of(member: SocialGroupMember, start: Stamp | None, end: Stamp | None) -> GroupMember:
    terms = [term for term in member.terms if _active(term, start, end)]
    ranks = [term.rank for term in terms if term.rank is not None]
    return GroupMember(character_id=member.character_id, member_id=member.id,
                       role="・".join(dict.fromkeys(term.role for term in terms)) or None,
                       rank=min(ranks) if ranks else None)


def chapter_groups(s: Session, story_id: int) -> ChapterGroups:
    story = common_query.get_row(s, Story, story_id)
    plots = s.scalars(select(Plot).where(Plot.story_id.in_(common_query.descendant_story_ids(s, story.id)))).all()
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
    edges = [edge for edge in s.scalars(select(SocialGroupParent).where(
        SocialGroupParent.social_group_id.in_(list(groups)), SocialGroupParent.parent_social_group_id.in_(list(groups)))
        .order_by(SocialGroupParent.id)).all() if _active(edge, start, end)]
    parents: dict[int, list[SocialGroupParent]] = {}
    for edge in edges:
        parents.setdefault(edge.social_group_id, []).append(edge)

    # 章の人物が一人でもじかに属する群れ・章にじかに置いた群れと、その上の群れを一番上までたどる
    shown: set[int] = set()
    pending = [member.social_group_id for member in members if member.character_id in cast]
    pending += [group.id for group in groups.values() if group.story_id == story.id]
    while pending:
        group_id = pending.pop()
        if group_id in shown:
            continue
        shown.add(group_id)
        pending.extend(edge.parent_social_group_id for edge in parents.get(group_id, []))

    ties = [tie for tie in s.scalars(select(SocialGroupTie).where(
        SocialGroupTie.social_group_1_id.in_(list(groups)), SocialGroupTie.social_group_2_id.in_(list(groups)))
        .order_by(SocialGroupTie.id)).all() if _active(tie, start, end)]
    near = {tie.social_group_2_id for tie in ties if tie.social_group_1_id in shown}
    near |= {tie.social_group_1_id for tie in ties if tie.social_group_2_id in shown}
    near |= {edge.social_group_id for edge in edges if edge.parent_social_group_id in shown}
    related: set[int] = set()
    pending = list(near - shown)
    while pending:
        group_id = pending.pop()
        if group_id in shown or group_id in related:
            continue
        related.add(group_id)
        pending.extend(edge.parent_social_group_id for edge in parents.get(group_id, []))
    listed = shown | related

    def ties_of(group_id: int) -> list[GroupTie]:
        result = []
        for tie in ties:
            own = tie.social_group_1_id == group_id
            other = tie.social_group_2_id if own else tie.social_group_1_id
            if group_id in (tie.social_group_1_id, tie.social_group_2_id) and other in listed and other != group_id:
                result.append(GroupTie(tie_id=tie.id, group_id=other, relation=tie.relation, stance=tie.stance, own=own))
        return result

    character_ids = {member.character_id for member in members if member.social_group_id in listed}
    characters = s.scalars(select(Character).where(Character.id.in_(character_ids)).order_by(Character.id)).all()
    return ChapterGroups(
        chapter=ChapterName(id=story.id, name=story.name), chapters=_siblings(s, story), start=start, end=end,
        characters=[ChapterCharacter(**relation_character_of(character).model_dump(), appears=cast.get(character.id) is False,
                                     mentioned=cast.get(character.id) is True)
                    for character in characters],
        groups=[Group(group_id=group_id, name=groups[group_id].name, kind=groups[group_id].kind,
                      link=f"/tables/social_group/{group_id}", related=group_id in related, ties=ties_of(group_id),
                      parents=[GroupParent(parent_group_id=edge.parent_social_group_id, member_role=edge.member_role)
                               for edge in parents.get(group_id, [])],
                      members=[_member_of(member, start, end) for member in members if member.social_group_id == group_id])
                for group_id in sorted(listed)])
