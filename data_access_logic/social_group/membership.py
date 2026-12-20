#!/usr/bin/env python3
"""ある時刻に、人物がどの群れに属し、どのルールに縛られ、どの群れを知っているか。人物役・人物モード・画面はここを通して読む。

- 所属は道でたどる。道の入口は、所属の行(`social_group_member`。始まりの決まった行)と、住まい(領分を持つ群れに、その場所か配下に
  住んでいれば住人)。入口から上へ `social_group_parent` の行(その時刻に効いているもの)をたどり、下の群れの成員を上の群れの成員とみなす。
  領分を持つ群れへは、その領分に住んでいるときだけ進む(住んでいなければ、道はそこで止まり、その先にも進まない)。
  その時刻にない群れ(`start`〜`end` の外)でも、道は止まる。
- 群れ × 人物で一人にまとめ、役は道ごとに残す。序列・内輪は、じかの所属の行の役(`terms`)から取る。
- ルールは、結びの行(`social_group_norm_character`)のある人物にだけ掛かる。成員かどうかは見ない。
- だれが何を知るかは知る相手の行だけで決まる。所属は本人と、入口の所属の行の知る相手が知る。
"""
from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from data_access_logic.query import common_query
from data_access_logic.query.period import alive_at, dated_alive_at
from db.schema import (
    CharacterLocation, KnowerMixin, SocialGroup, SocialGroupMember, SocialGroupMemberTerm, SocialGroupNorm, SocialGroupNormCharacter,
    SocialGroupMemberKnower, SocialGroupParent, SocialGroupTie, SocialGroupView,
)
from db.stamp import Stamp

# 上へたどる深さの上限(壊れた行があっても止まるように)
_DEPTH_LIMIT = 16
# 住人としての役
RESIDENT_ROLE = "住人"
_LEVELS = ("無", "低", "並", "高", "必")

# 守り具合(忠実度 × 強制度)。人物役には段と一緒にこの言葉を渡し、最後に守るか破るかは人物役が場面とわけを秤にかけて決める
ALWAYS = "絶対守る"
UNLESS_REASON = "理由があれば破る"
NEVER = "守らない"
_COMPLIANCE: dict[str, tuple[str, ...]] = {
    # 強制度    無             低             並             高             必
    "無": (NEVER, NEVER, UNLESS_REASON, UNLESS_REASON, UNLESS_REASON),
    "低": (NEVER, UNLESS_REASON, UNLESS_REASON, UNLESS_REASON, UNLESS_REASON),
    "並": (UNLESS_REASON, UNLESS_REASON, UNLESS_REASON, UNLESS_REASON, ALWAYS),
    "高": (UNLESS_REASON, UNLESS_REASON, ALWAYS, ALWAYS, ALWAYS),
    "必": (ALWAYS, ALWAYS, ALWAYS, ALWAYS, ALWAYS),
}


def compliance(enforcement: str | None, fidelity: str | None) -> str:
    """段が空なら並と読む。"""
    return _COMPLIANCE[fidelity or "並"][_LEVELS.index(enforcement or "並")]


class Role(BaseModel):
    role: str
    # 役の入口の所属の行(住人として入った役は None)。だれがこの役を知るかを決める
    entry_member_id: int | None = None


class Membership(BaseModel):
    group_id: int
    # じかの所属の行(無ければ、住人か下の群れからのみなしで入った)
    member_id: int | None = None
    roles: list[Role]
    rank: int | None = None
    inner: bool = False
    # 入口から何段上か(じかの所属と住人は 0)
    depth: int


class Binding(BaseModel):
    binding_id: int
    norm_id: int
    group_id: int


def residence_location_ids(s: Session, character_id: int, time: Stamp) -> list[int]:
    """その時刻の住まいと、その祖先の場所。住まいが無ければ空。"""
    location_id = s.scalars(select(CharacterLocation.location_id).where(
        CharacterLocation.character_id == character_id, alive_at(CharacterLocation, time))
        .order_by(CharacterLocation.start.desc().nulls_last(), CharacterLocation.id.desc())).first()
    return [] if location_id is None else common_query.ancestor_location_ids(s, location_id)


def _alive_territories(s: Session, ids: Sequence[int], time: Stamp) -> dict[int, int | None]:
    """その時刻にある群れの id と、その領分の場所。群れの行として読むと、selectin の子の行まで一つずつ読む。"""
    if not ids:
        return {}
    return dict(s.execute(select(SocialGroup.id, SocialGroup.territory_location_id).where(
        SocialGroup.id.in_(list(ids)), alive_at(SocialGroup, time))).all())


def term_at(member: SocialGroupMember, time: Stamp) -> SocialGroupMemberTerm | None:
    return next((term for term in member.terms if term.start is not None and term.start <= time
                 and (term.end is None or term.end > time)), None)


def memberships_of(s: Session, character_id: int, time: Stamp) -> list[Membership]:
    """人物がその時刻に属する群れ(じかの所属と住人 → みなしの上の群れの順)。
    じかの所属の行に役のある群れには、下の群れからたどった役(上下の行の `member_role`)を足さない(警備隊の隊長が、
    昼の隊を通って警備隊の「隊員」にもならないように)。道はそのまま上へたどる。"""
    residence = set(residence_location_ids(s, character_id, time))
    members = s.scalars(select(SocialGroupMember).where(
        SocialGroupMember.character_id == character_id, dated_alive_at(SocialGroupMember, time))
        .order_by(SocialGroupMember.id)).all()
    # 道: (群れ, 役, 入口の所属の行, 深さ)
    starts: list[tuple[int, str | None, int | None, int]] = []
    direct: dict[int, SocialGroupMember] = {}
    for member in members:
        direct.setdefault(member.social_group_id, member)
        term = term_at(member, time)
        starts.append((member.social_group_id, term.role if term is not None else None, member.id, 0))
    direct_roled = {member.social_group_id for member in members if (term := term_at(member, time)) is not None and term.role}
    if residence:
        for group_id in s.scalars(select(SocialGroup.id).where(
                SocialGroup.territory_location_id.in_(list(residence)), alive_at(SocialGroup, time))
                .order_by(SocialGroup.id)).all():
            starts.append((group_id, RESIDENT_ROLE, None, 0))

    edges: dict[int, list[SocialGroupParent]] = {}
    for edge in s.scalars(select(SocialGroupParent).where(alive_at(SocialGroupParent, time))).all():
        edges.setdefault(edge.social_group_id, []).append(edge)
    # たどりうる群れ(入口と、上下の行の上の群れ)をまとめて読む。一段ごとに読むと、人物一人で問いが数十になる
    alive = _alive_territories(s, list({group_id for group_id, *_ in starts}
                                  | {edge.parent_social_group_id for rows in edges.values() for edge in rows}), time)

    found: dict[int, Membership] = {}
    seen: set[tuple[int, str | None, int | None]] = set()
    queue = [path for path in starts if path[0] in alive]
    while queue:
        group_id, role, entry, depth = queue.pop(0)
        if (group_id, role, entry) in seen:
            continue
        seen.add((group_id, role, entry))
        membership = found.setdefault(group_id, Membership(group_id=group_id, roles=[], depth=depth))
        membership.depth = min(membership.depth, depth)
        if role is not None and not (depth > 0 and group_id in direct_roled) \
                and all((known.role, known.entry_member_id) != (role, entry) for known in membership.roles):
            membership.roles.append(Role(role=role, entry_member_id=entry))
        if depth >= _DEPTH_LIMIT:
            continue
        for edge in edges.get(group_id, []):
            parent_id = edge.parent_social_group_id
            if parent_id not in alive:
                continue
            territory = alive[parent_id]
            if territory is not None and territory not in residence:
                continue
            queue.append((parent_id, edge.member_role, entry, depth + 1))

    for group_id, membership in found.items():
        member = direct.get(group_id)
        if member is None:
            continue
        membership.member_id = member.id
        term = term_at(member, time)
        if term is not None:
            membership.rank, membership.inner = term.rank, term.inner
    return sorted(found.values(), key=lambda membership: (membership.depth, membership.group_id))


def bindings_of(s: Session, character_id: int, time: Stamp) -> list[Binding]:
    """人物がその時刻に縛られているルール(結びの行も、ルールも、その時刻に効いているもの)。"""
    rows = s.scalars(select(SocialGroupNormCharacter).join(SocialGroupNorm).where(
        SocialGroupNormCharacter.character_id == character_id, dated_alive_at(SocialGroupNormCharacter, time),
        alive_at(SocialGroupNorm, time)).order_by(SocialGroupNorm.social_group_id, SocialGroupNorm.id)).all()
    norms = {norm.id: norm for norm in s.scalars(select(SocialGroupNorm).where(
        SocialGroupNorm.id.in_([row.social_group_norm_id for row in rows]))).all()}
    return [Binding(binding_id=row.id, norm_id=row.social_group_norm_id,
                    group_id=norms[row.social_group_norm_id].social_group_id) for row in rows]


def knows(knowers: Sequence[KnowerMixin], viewer_id: int, time: Stamp) -> bool:
    """知った時刻の決まっていない相手は、まだ知らないものとする(`character/knowledge.py` の `knows` と同じ)。"""
    return any(knower.knower_id == viewer_id and knower.start is not None and knower.start <= time for knower in knowers)


def visible_roles(s: Session, viewer_id: int, other_id: int, time: Stamp) -> list[tuple[int, str]]:
    """`viewer_id` の人物が知っている、`other_id` の人物の所属(群れ id と役)。入口の所属の行の知る相手に入っていれば知る。
    住人としての役は、相手を知っていれば知る(住まいは見れば分かる)。"""
    if viewer_id == other_id:
        return [(membership.group_id, role.role) for membership in memberships_of(s, other_id, time)
                for role in membership.roles]
    memberships = memberships_of(s, other_id, time)
    entry_ids = {role.entry_member_id for membership in memberships for role in membership.roles} - {None}
    # 所属の行として読むと selectin の子の行まで読むので、知る相手の行だけを引く
    known = set(s.scalars(select(SocialGroupMemberKnower.social_group_member_id).where(
        SocialGroupMemberKnower.social_group_member_id.in_(entry_ids), SocialGroupMemberKnower.knower_id == viewer_id,
        SocialGroupMemberKnower.start.is_not(None), SocialGroupMemberKnower.start <= time)).all()) if entry_ids else set()
    return [(membership.group_id, role.role) for membership in memberships for role in membership.roles
            if role.entry_member_id is None or role.entry_member_id in known]


def child_group_ids(s: Session, group_id: int, time: Stamp) -> list[int]:
    """その時刻に `group_id` のすぐ下にある群れ(上下の行も、下の群れも、その時刻に効いているもの)。"""
    return list(s.scalars(select(SocialGroupParent.social_group_id).join(
        SocialGroup, SocialGroup.id == SocialGroupParent.social_group_id).where(
        SocialGroupParent.parent_social_group_id == group_id, alive_at(SocialGroupParent, time), alive_at(SocialGroup, time))
        .order_by(SocialGroupParent.social_group_id)).all())


def known_group_ids(s: Session, viewer_id: int, time: Stamp, member_group_ids: set[int]) -> list[int]:
    """成員でないのに知っている群れ(表の顔を知る場所に住んでいる・外からの見方の行がある)。"""
    residence = residence_location_ids(s, viewer_id, time)
    by_place = set(s.scalars(select(SocialGroup.id).where(
        SocialGroup.known_location_id.in_(residence), alive_at(SocialGroup, time))).all()) if residence else set()
    by_view = set(s.scalars(select(SocialGroupView.social_group_id).where(
        SocialGroupView.character_id == viewer_id, dated_alive_at(SocialGroupView, time))).all())
    return sorted((by_place | by_view) - member_group_ids)


def known_ties(s: Session, viewer_id: int, group_ids: Sequence[int], time: Stamp) -> list[SocialGroupTie]:
    """`group_ids` の群れが片側にいて、その時刻に続き、`viewer_id` が知っている線。
    線は群れの上下と同じく群れどうしの形なので、始まりが空なら前からあるものとして読む。いつ知ったかは知る相手の行の始まりで決まる。"""
    rows = s.scalars(select(SocialGroupTie).where(
        or_(SocialGroupTie.social_group_1_id.in_(list(group_ids)), SocialGroupTie.social_group_2_id.in_(list(group_ids))),
        alive_at(SocialGroupTie, time)).order_by(SocialGroupTie.id)).all()
    return [row for row in rows if knows(row.knowers, viewer_id, time)]
