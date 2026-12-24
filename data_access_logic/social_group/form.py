#!/usr/bin/env python3
"""群れの入口の引数。修正の入口は、渡した欄だけを直す(配列は渡せばまるごと置き換える。子の行を一つだけ足す・直す・消すなら、
行ごとの入口(`AppendSocialGroupParent` など)と、その直しの形(`*Change`))。"""
from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field, field_validator

from data_access_logic.knowers import KnowerRow
from data_access_logic.material import Form, References, Timestamp
from data_access_logic.social_group.record import (
    SocialGroupHistoryRow, SocialGroupMemberHistoryRow, SocialGroupMemberTermRow, SocialGroupNormCharacterRow,
    SocialGroupParentRow,
)
from db.schema import PersonalityLevel

_CALENDAR_FIELD = Field(default=None, description="この行と子の行の時刻を数える暦。足すとき省けば作品の暦")


def _not_cleared(value: Any) -> Any:
    if value is None:
        raise ValueError("空にできない")
    return value


class SocialGroupCreateForm(Form):
    name: str = Field(min_length=1)
    reading: str | None = None
    # 国・都市・町・村・家・親族・冒険者・冒険者チーム・商会・組・教団など(タグ。扱いは分けない)
    kind: str = Field(min_length=1)
    story_id: Annotated[int | None, References("story")] = None
    custom_stamp_id: Annotated[int | None, References("custom_stamp")] = _CALENDAR_FIELD
    public_name: str | None = None
    territory_location_id: Annotated[int | None, References("location")] = None
    known_location_id: Annotated[int | None, References("location")] = None
    base_location_id: Annotated[int | None, References("location")] = None
    influence: PersonalityLevel | None = None
    hierarchy: PersonalityLevel | None = None
    closedness: PersonalityLevel | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    text: str = ""
    public_text: str | None = None
    plot: str | None = None
    parents: list[SocialGroupParentRow] = []
    histories: list[SocialGroupHistoryRow] = []


class SocialGroupUpdateForm(Form):
    id: int
    name: str | None = Field(default=None, min_length=1)
    reading: str | None = None
    kind: str | None = Field(default=None, min_length=1)
    story_id: Annotated[int | None, References("story")] = None
    custom_stamp_id: Annotated[int | None, References("custom_stamp")] = _CALENDAR_FIELD
    public_name: str | None = None
    territory_location_id: Annotated[int | None, References("location")] = None
    known_location_id: Annotated[int | None, References("location")] = None
    base_location_id: Annotated[int | None, References("location")] = None
    influence: PersonalityLevel | None = None
    hierarchy: PersonalityLevel | None = None
    closedness: PersonalityLevel | None = None
    start: Timestamp | None = None
    # 付ければ、その群れの開いた上下・所属・ルール・線・見方の行も同じ時刻で閉じる
    end: Timestamp | None = None
    text: str | None = None
    public_text: str | None = None
    plot: str | None = None
    parents: list[SocialGroupParentRow] | None = None
    histories: list[SocialGroupHistoryRow] | None = None

    @field_validator("name", "kind", "text")
    @classmethod
    def _required(cls, value: Any) -> Any:
        return _not_cleared(value)


class SocialGroupMemberCreateForm(Form):
    social_group_id: Annotated[int, References("social_group")]
    character_id: Annotated[int, References("character")]
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    terms: list[SocialGroupMemberTermRow] = []
    # 所属を知る人物(本人は入れなくても知る)
    knowers: list[KnowerRow] = []
    histories: list[SocialGroupMemberHistoryRow] = []


class SocialGroupMemberUpdateForm(Form):
    id: int
    social_group_id: Annotated[int | None, References("social_group")] = None
    character_id: Annotated[int | None, References("character")] = None
    text: str | None = None
    start: Timestamp | None = None
    # 付けると、その人物がまだ縛られているこの群れのルールの結びを `open_bindings` で返す
    end: Timestamp | None = None
    terms: list[SocialGroupMemberTermRow] | None = None
    knowers: list[KnowerRow] | None = None
    histories: list[SocialGroupMemberHistoryRow] | None = None

    @field_validator("social_group_id", "character_id")
    @classmethod
    def _required(cls, value: Any) -> Any:
        return _not_cleared(value)


class SocialGroupNormCreateForm(Form):
    social_group_id: Annotated[int, References("social_group")]
    # 掟・作法・禁忌・しがらみ・方針
    kind: str = "掟"
    # 空なら並
    enforcement: PersonalityLevel | None = None
    situation: str | None = None
    text: str = Field(min_length=1)
    sanction: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    # 縛られる人物と忠実度。行の無い人物には掛からない
    characters: list[SocialGroupNormCharacterRow] = []


class SocialGroupNormUpdateForm(Form):
    id: int
    social_group_id: Annotated[int | None, References("social_group")] = None
    kind: str | None = None
    enforcement: PersonalityLevel | None = None
    situation: str | None = None
    text: str | None = Field(default=None, min_length=1)
    sanction: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    characters: list[SocialGroupNormCharacterRow] | None = None

    @field_validator("social_group_id", "kind", "text")
    @classmethod
    def _required(cls, value: Any) -> Any:
        return _not_cleared(value)


class SocialGroupTieCreateForm(Form):
    social_group_1_id: Annotated[int, References("social_group")]
    social_group_2_id: Annotated[int, References("social_group")]
    relation: str = Field(min_length=1)
    # 味方・中立・敵(social_group_1 から見た向き)
    stance: str = "中立"
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    knowers: list[KnowerRow] = []


class SocialGroupTieUpdateForm(Form):
    id: int
    social_group_1_id: Annotated[int | None, References("social_group")] = None
    social_group_2_id: Annotated[int | None, References("social_group")] = None
    relation: str | None = Field(default=None, min_length=1)
    stance: str | None = None
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    knowers: list[KnowerRow] | None = None

    @field_validator("social_group_1_id", "social_group_2_id", "relation", "stance")
    @classmethod
    def _required(cls, value: Any) -> Any:
        return _not_cleared(value)


class SocialGroupViewCreateForm(Form):
    character_id: Annotated[int, References("character")]
    social_group_id: Annotated[int, References("social_group")]
    custom_stamp_id: Annotated[int | None, References("custom_stamp")] = _CALENDAR_FIELD
    called: str | None = None
    relation: str = Field(min_length=1)
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None


class SocialGroupViewUpdateForm(Form):
    id: int
    character_id: Annotated[int | None, References("character")] = None
    social_group_id: Annotated[int | None, References("social_group")] = None
    custom_stamp_id: Annotated[int | None, References("custom_stamp")] = _CALENDAR_FIELD
    called: str | None = None
    relation: str | None = Field(default=None, min_length=1)
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None

    @field_validator("character_id", "social_group_id", "relation")
    @classmethod
    def _required(cls, value: Any) -> Any:
        return _not_cleared(value)


class SocialGroupParentChange(Form):
    """群れの上下の行一つの直し。渡した欄だけを直す(空にする欄は null を渡す)。"""

    # 渡すなら空にできない
    parent_social_group_id: Annotated[int, References("social_group")] = Field(default=None)
    member_role: str | None = None
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None


class SocialGroupHistoryChange(Form):
    """群れの来歴の行一つの直し。渡した欄だけを直す(空にする欄は null を渡す)。"""

    start: Timestamp | None = None
    # 渡すなら空にできない
    description: str = Field(default=None, min_length=1)
    # 渡せば知る相手をまるごと置き換える
    knowers: list[KnowerRow] | None = None


class SocialGroupMemberHistoryChange(SocialGroupHistoryChange):
    """所属の来歴の行一つの直し。渡した欄だけを直す(空にする欄は null を渡す)。"""

    # 功・背き・処分・貸し・借り・出来事。渡すなら空にできない
    kind: str = Field(default=None, min_length=1)


class SocialGroupMemberTermChange(Form):
    """所属の役と序列の行一つの直し。渡した欄だけを直す(空にする欄は null を渡す)。"""

    # 渡すなら空にできない
    role: str = Field(default=None, min_length=1)
    rank: int | None = Field(default=None, ge=1)
    inner: bool = Field(default=None)
    start: Timestamp | None = None
    end: Timestamp | None = None


class SocialGroupNormCharacterChange(Form):
    """ルールと人物の結びの行一つの直し。渡した欄だけを直す(空にする欄は null を渡す)。"""

    # 渡すなら空にできない
    character_id: Annotated[int, References("character")] = Field(default=None)
    fidelity: PersonalityLevel | None = None
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
