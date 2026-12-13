#!/usr/bin/env python3
"""群れの行の形。入口の引数(子の行)とレスポンスの両方に使う。"""
from __future__ import annotations

from typing import Any

from pydantic import ConfigDict, Field, field_validator

from data_access_logic.knowers import KnowerRow
from data_access_logic.material import Form, Material, Timestamp
from db.schema import PersonalityLevel


class _ChildRow(Form):
    """群れ・所属・ルールの子の行(親への外部キーは持たない)。`id` は読み出しで入る。配列で渡すときは、入れれば今ある行をその id で指し、
    空なら新しい行か、来歴は始まりの時刻、ほかは並びで当てる行(`db/child_lists.py`)。行を一つだけ足す・直す・消すなら、
    配列を渡さず行ごとの入口(`AppendSocialGroupParent` など)を使う。"""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int | None = None


class SocialGroupParentRow(_ChildRow):
    """この群れが属する上の群れ。同じ時刻に親をいくつ持ってもよい。離反は行を end で閉じ、新しい行を足す。"""

    parent_social_group_id: int
    # 下の群れの成員が、上の群れで持つ役(冒険者・分家の者・領民)
    member_role: str | None = None
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None


class _HistoryRow(_ChildRow):
    """来歴の行。"""

    # 起きた時刻。空なら時期が決まっていない(人物役には渡さない)
    start: Timestamp | None = None
    description: str = Field(min_length=1)
    # 知る相手。渡さなければ、今ある行は今のまま、新しい行は既定(群れの来歴はだれも知らない、所属の来歴は本人だけが知る)
    knowers: list[KnowerRow] | None = None


class SocialGroupHistoryRow(_HistoryRow):
    pass


class SocialGroupMemberHistoryRow(_HistoryRow):
    # 功・背き・処分・貸し・借り・出来事
    kind: str = "出来事"

    @field_validator("kind", mode="before")
    @classmethod
    def _default_kind(cls, value: Any) -> Any:
        # GUI は足した子の行の欄を null で埋めて送る
        return "出来事" if value is None else value


class SocialGroupMemberTermRow(_ChildRow):
    """所属の中の役と序列。役が変わったら前の行を閉じて新しい行を足す。"""

    role: str = Field(min_length=1)
    # 1 が頭で、数が大きいほど下。空なら序列の外
    rank: int | None = Field(default=None, ge=1)
    inner: bool = False
    start: Timestamp | None = None
    end: Timestamp | None = None


class SocialGroupNormCharacterRow(_ChildRow):
    """ルールに縛られる人物と忠実度。行の無い人物には、ルールは掛からない。"""

    character_id: int
    # 空なら並
    fidelity: PersonalityLevel | None = None
    # なぜそう受け止めているか(本人だけに渡す)
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None


class SocialGroupRecord(Material):
    id: int
    origin: str = "user"
    story_id: int | None = None
    custom_stamp_id: int | None = None
    name: str
    kind: str
    public_name: str | None = None
    territory_location_id: int | None = None
    known_location_id: int | None = None
    base_location_id: int | None = None
    influence: PersonalityLevel | None = None
    hierarchy: PersonalityLevel | None = None
    closedness: PersonalityLevel | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    text: str
    public_text: str | None = None
    plot: str | None = None
    parents: list[SocialGroupParentRow]
    histories: list[SocialGroupHistoryRow]
    # 群れに end を付けたときに、同じ時刻で閉じた行(表と id)
    closed: list[str] = []


class SocialGroupMemberRecord(Material):
    id: int
    origin: str = "user"
    social_group_id: int
    character_id: int
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    terms: list[SocialGroupMemberTermRow]
    knowers: list[KnowerRow]
    histories: list[SocialGroupMemberHistoryRow]
    # 所属を閉じたとき、その人物がまだ縛られているこの群れのルールの結び(social_group_norm_character の id)。
    # 抜けても縛られるなら残し、縛りも解けるなら閉じる
    open_bindings: list[int] = []


class SocialGroupNormRecord(Material):
    id: int
    origin: str = "user"
    social_group_id: int
    kind: str
    enforcement: PersonalityLevel | None = None
    situation: str | None = None
    text: str
    sanction: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    characters: list[SocialGroupNormCharacterRow]


class SocialGroupTieRecord(Material):
    id: int
    origin: str = "user"
    social_group_1_id: int
    social_group_2_id: int
    relation: str
    stance: str
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    knowers: list[KnowerRow]


class SocialGroupViewRecord(Material):
    id: int
    origin: str = "user"
    character_id: int
    social_group_id: int
    custom_stamp_id: int | None = None
    called: str | None = None
    relation: str
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
