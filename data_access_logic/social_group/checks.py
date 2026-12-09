#!/usr/bin/env python3
"""群れの書き込みの検査と、群れに end を付けたときに開いた行を閉じる処理。"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from db.schema import (
    SocialGroup, SocialGroupMember, SocialGroupNorm, SocialGroupNormCharacter, SocialGroupParent, SocialGroupTie,
    SocialGroupView,
)
from db.stamp import Stamp

# 上下をたどる深さの上限(輪の検査で、壊れた行があっても止まるように)
_DEPTH_LIMIT = 64

Span = tuple[Stamp | None, Stamp | None]


def overlaps(a: Span, b: Span) -> bool:
    """半開区間 [start, end) どうしが重なるか。空の端は限りが無い。"""
    start = max((value for value in (a[0], b[0]) if value is not None), default=None)
    end = min((value for value in (a[1], b[1]) if value is not None), default=None)
    return start is None or end is None or start < end


def _intersection(a: Span, b: Span) -> Span:
    start = max((value for value in (a[0], b[0]) if value is not None), default=None)
    end = min((value for value in (a[1], b[1]) if value is not None), default=None)
    return start, end


def check_span(row: Any, label: str) -> None:
    if row.start is not None and row.end is not None and row.end <= row.start:
        raise ValueError(f"{label}: end({row.end})は start({row.start})より後にする")


def check_parents(s: Session, group: SocialGroup) -> None:
    """自分を親にしない、同じ親との行の期間を重ねない、輪を作らない(時刻のどこかで、上へたどって自分に戻らない)。

    輪の検査は、道ごとに通った行の期間の重なりを持ち回し、重なりが空になった道は打ち切る(どの時刻にも同時に効かない道は輪でない)。"""
    rows = list(group.parents)
    for row in rows:
        check_span(row, "parents")
        if group.id is not None and row.parent_social_group_id == group.id:
            raise ValueError("群れを自分の親にはできない")
    for index, row in enumerate(rows):
        for other in rows[index + 1:]:
            if other.parent_social_group_id == row.parent_social_group_id and overlaps(
                    (row.start, row.end), (other.start, other.end)):
                raise ValueError(f"上の群れ id={row.parent_social_group_id} との行の期間が重なっている")
    if group.id is None:
        # 足したばかりの群れは、ほかの群れから親として指されていないので、輪にならない
        return
    edges: dict[int, list[tuple[int, Span]]] = {}
    for edge in s.scalars(select(SocialGroupParent).where(SocialGroupParent.social_group_id != group.id)).all():
        edges.setdefault(edge.social_group_id, []).append((edge.parent_social_group_id, (edge.start, edge.end)))
    edges[group.id] = [(row.parent_social_group_id, (row.start, row.end)) for row in rows]
    stack: list[tuple[int, Span, int]] = [(parent, span, 1) for parent, span in edges[group.id]]
    while stack:
        current, span, depth = stack.pop()
        if current == group.id:
            raise ValueError("上の群れをたどると、この群れに戻る(輪になる)")
        if depth >= _DEPTH_LIMIT:
            continue
        for parent, edge_span in edges.get(current, []):
            if overlaps(span, edge_span):
                stack.append((parent, _intersection(span, edge_span), depth + 1))


def check_territory(s: Session, group: SocialGroup) -> None:
    """同じ場所を領分にする群れは、期間を重ねて置けない。"""
    if group.territory_location_id is None:
        return
    others = s.scalars(select(SocialGroup).where(
        SocialGroup.territory_location_id == group.territory_location_id,
        SocialGroup.id != group.id if group.id is not None else True)).all()
    for other in others:
        if overlaps((group.start, group.end), (other.start, other.end)):
            raise ValueError(f"場所 id={group.territory_location_id} は、群れ id={other.id}({other.name})の領分と期間が重なる")


def check_bindings(rows: Sequence[SocialGroupNormCharacter]) -> None:
    """同じ人物の結びの行は、期間を重ねない。"""
    for row in rows:
        check_span(row, "characters")
    for index, row in enumerate(rows):
        for other in rows[index + 1:]:
            if other.character_id == row.character_id and overlaps((row.start, row.end), (other.start, other.end)):
                raise ValueError(f"人物 id={row.character_id} の結びの行の期間が重なっている")


def _close(rows: Iterable[Any], end: Stamp, table: str, closed: list[str]) -> None:
    """開いた行と、群れの終わりより後まで続く行(終わりを早めたとき)を、群れの終わりで閉じる。終わりより後に始まる行は触らない。"""
    for row in rows:
        if (row.end is None or row.end > end) and (row.start is None or row.start < end):
            row.end = end
            closed.append(f"{table} id={row.id}")


def close_with_group(s: Session, group: SocialGroup) -> list[str]:
    """群れがなくなった時刻で、その群れの上下・所属(と役)・ルール(と結び)・線・見方の行のうち、その時刻より後まで続く行を閉じる。"""
    end = group.end
    if end is None:
        return []
    closed: list[str] = []
    _close(s.scalars(select(SocialGroupParent).where(or_(
        SocialGroupParent.social_group_id == group.id, SocialGroupParent.parent_social_group_id == group.id))).all(),
        end, "social_group_parent", closed)
    members = s.scalars(select(SocialGroupMember).where(SocialGroupMember.social_group_id == group.id)).all()
    _close(members, end, "social_group_member", closed)
    _close((term for member in members for term in member.terms), end, "social_group_member_term", closed)
    norms = s.scalars(select(SocialGroupNorm).where(SocialGroupNorm.social_group_id == group.id)).all()
    _close(norms, end, "social_group_norm", closed)
    _close((row for norm in norms for row in norm.characters), end, "social_group_norm_character", closed)
    _close(s.scalars(select(SocialGroupTie).where(or_(
        SocialGroupTie.social_group_1_id == group.id, SocialGroupTie.social_group_2_id == group.id))).all(),
        end, "social_group_tie", closed)
    _close(s.scalars(select(SocialGroupView).where(SocialGroupView.social_group_id == group.id)).all(),
           end, "social_group_view", closed)
    return closed


def open_bindings(s: Session, member: SocialGroupMember) -> list[int]:
    """所属の終わりの時刻に、その人物がまだ縛られているこの群れのルールの結び。"""
    if member.end is None:
        return []
    rows = s.scalars(select(SocialGroupNormCharacter).join(SocialGroupNorm).where(
        SocialGroupNorm.social_group_id == member.social_group_id,
        SocialGroupNormCharacter.character_id == member.character_id,
        or_(SocialGroupNormCharacter.start.is_(None), SocialGroupNormCharacter.start < member.end),
        or_(SocialGroupNormCharacter.end.is_(None), SocialGroupNormCharacter.end > member.end))
        .order_by(SocialGroupNormCharacter.id)).all()
    return [row.id for row in rows]
