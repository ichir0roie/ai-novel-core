#!/usr/bin/env python3
"""人物の体に残る跡(傷・欠損・歪み)と装いを、由来から決める。

一度に AI に決めさせると、立場から連想しやすい取り合わせ(兵なら顔の刀傷、職人なら前掛け)に毎回寄る。そこで、由来を先に
サイコロで選び、そこから体に出る特徴をサイコロで選んで、人物ごとの個性にする。
1. 跡の数をサイコロで決め(`constants.MARK_COUNT_WEIGHTS`)、0 でなければ、来歴の出来事を元に、体に跡を残しうる由来の候補を
   `MARK_ORIGIN_CANDIDATE_COUNT` 個まで AI に挙げさせる(来歴に戦いがあれば、どの戦いで誰と何でどう負ったかまで)。
   跡の残らない由来は除き、残りから数だけサイコロで選ぶ。跡の残る由来が無ければ跡は付けない
2. 選んだ由来ごとに、その出来事で負いうる部位と形(`constants.MARK_KINDS`)の候補を、部位を重ねずに
   `MARK_FEATURE_CANDIDATE_COUNT` 個 AI に出させ、サイコロで一つ選ぶ。同じ由来でも、どこにどう残るかが分かれる
3. 装いは、参考文化・気候・生業の衣服を土台に、互いに違う由来の種類(`constants.OUTFIT_SOURCES`)で
   `OUTFIT_CANDIDATE_COUNT` 個 AI に出させ、サイコロで一つ選ぶ。選んだ跡を渡し、跡に合わせた身なりも由来の一つにできる

跡の由来は来歴の節目に置く。人目に見える跡は、装いの物(種別「装い」のスキル)の一つにし、行は跡を負った年から始める。
服に隠れる跡は装いにしない。どの跡も、どこにどう残ったかを来歴の節目に書き添える。装いは身に着けている物ごとに一つの装いの物にし、
物ごとの由来をスキルの本文(作者だけが読む)に置く。
"""
from __future__ import annotations

import logging
import random
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer

from ai.instructions.materials import TIME_NOTE
from ai.instructions.naming import NAME_PLACEHOLDER
from data_access_logic import constants
from data_access_logic.ai_client import AIClient
from data_access_logic.character.generator_models import BirthLocationMaterial, HistoryItemDraft, born_location_for_prompt
from data_access_logic.material import Material
from db.schema import StyleScope
from db.stamp import Stamp

logger = logging.getLogger(__name__)

_PLACEHOLDER_NOTE = f"文の中でこの人物を指すときは、名前を書かず必ず「{NAME_PLACEHOLDER}」と書く。"

_ORIGIN_SYSTEM = f"""\
人物1件の体に跡を残しうる出来事(由来)の候補を挙げる。
来歴の出来事を元にする。来歴に戦い・事故・病・罰などがあれば、どの戦い・出来事で、相手・得物・道具が何で、どう負ったかまで決める。
来歴だけで足りなければ、来歴と食い違わない歳と場所に、出身の土地・時代・生業から来る出来事を足してよい。現在の歳より後には置かない。
人物の立場・生業から連想しやすい出来事に寄せない。
由来の種類は渡す一覧から選ぶ。同じ出来事を二度挙げない。
event には、いつ・どこで何が起き、相手・得物・道具が何で、どう手当てしたか(しなかったか)を1〜2文で書く。体のどこを傷めたか・どんな跡が残ったかは書かない(部位と形はあとで別に決める)。
leaves_mark は、その出来事の跡が今も見て・触って分かる形で体に残るなら true、癒えて残らないなら false。
「作者の指定」に跡が書かれていれば、それを由来の候補に入れる。
{_PLACEHOLDER_NOTE}

{TIME_NOTE}"""

_FEATURE_SYSTEM = f"""\
人物1件が渡す出来事で負った体の跡の、部位と形の候補を出す。
候補はどれもその出来事の内容と食い違わず、その出来事で負いうるものにし、候補どうしで部位を重ねない。部位は左右・場所を具体に書く。
形は渡す一覧から選ぶ。
covered は、その部位がふだんの服に隠れるなら true。
look には、今その跡がどう見えるか(大きさ・色・形・引きつれ・動きへの障り)を、出来事と部位から来る具体で1文に書く。
「作者の指定」に跡の部位・形が書かれていれば、それに従う。
{_PLACEHOLDER_NOTE}

{TIME_NOTE}"""

_OUTFIT_SYSTEM = f"""\
人物1件の、ふだんの装いの候補を出す。
装いは、出身の参考地域・参考文化・参考時代と、その土地の気候・生業から来る衣服を土台にし、そのうえで由来の種類一つから特徴を付ける。
由来の種類は渡す一覧から選び、候補どうしで種類を重ねない。
人物の立場・生業から連想しやすい身なりに寄せず、由来から考える。
items には、身に着けている物・人目に見える持ち物を、物ごとに一つずつ(髪の結い方・外套・腰の剣を一つにまとめない)書く。ふだんの服(上着・履き物など)を一つ以上入れる。
物ごとの origin には、その物がどこから来たか(土地の慣わし・生業・来歴のどの出来事・誰から得たか)を1文で書く。
体に残る跡そのものは書かない(跡に合わせた身なりは書いてよい)。人に隠している物・印は書かない。
「作者の指定」に装いが書かれていれば、それに従う。
{_PLACEHOLDER_NOTE}

{TIME_NOTE}"""


class LooksMaterial(Material):
    time: Stamp
    age: int
    sex: str | None = None
    height: float | None = None
    build: str | None = None
    text: str
    history: list[HistoryItemDraft]
    born_location: BirthLocationMaterial | None = None
    # 作者が下書きに書いた説明。跡・装いが書かれていれば従う
    hint_text: str | None = None


def _person_for_prompt(material: LooksMaterial) -> dict[str, Any]:
    return {
        "現在の時刻": str(material.time),
        "出身": born_location_for_prompt(material.born_location),
        "人物": {
            "年齢": material.age, "性別": material.sex, "背丈": material.height, "体格": material.build,
            "説明": material.text,
            "来歴": [{"歳": item.age, "内容": item.text} for item in material.history],
        },
        "作者の指定": material.hint_text,
    }


class OriginRequestSerialized(LooksMaterial):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {**_person_for_prompt(self), "由来の種類": list(constants.MARK_CAUSES)}


class MarkOriginDraft(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    cause: str = Field(description="由来の種類", json_schema_extra={"enum": list(constants.MARK_CAUSES)})
    age: int = Field(ge=0, description="出来事の歳")
    event: str = Field(description="出来事。1〜2文")
    leaves_mark: bool = Field(description="今も体に跡が残るか")

    @field_validator("event")
    @classmethod
    def _stripped(cls, value: str) -> str:
        return value.strip()


class MarkOriginCandidates(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    candidates: list[MarkOriginDraft] = Field(description=f"由来の候補。{constants.MARK_ORIGIN_CANDIDATE_COUNT} 個まで")


class FeatureRequest(Material):
    person: LooksMaterial
    origin: MarkOriginDraft
    # 前に選んだ跡の部位。重ねない
    taken_parts: list[str] = []


class FeatureRequestSerialized(FeatureRequest):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {
            **_person_for_prompt(self.person),
            "出来事": {"種類": self.origin.cause, "歳": self.origin.age, "内容": self.origin.event},
            "跡の形": list(constants.MARK_KINDS),
            "ほかの跡で使った部位(重ねない)": self.taken_parts,
        }


class MarkFeatureDraft(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    kind: str = Field(description="跡の形", json_schema_extra={"enum": list(constants.MARK_KINDS)})
    part: str = Field(description="部位(「左の頬」「右手の薬指」)")
    covered: bool = Field(description="ふだんの服に隠れるか")
    look: str = Field(description="今の跡の見え方。1文")

    @field_validator("part", "look")
    @classmethod
    def _stripped(cls, value: str) -> str:
        return value.strip()


class MarkFeatureCandidates(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    candidates: list[MarkFeatureDraft] = Field(
        description=f"部位と形の候補。{constants.MARK_FEATURE_CANDIDATE_COUNT} 個。部位を重ねない")


class ChosenMark(BaseModel):
    origin: MarkOriginDraft
    feature: MarkFeatureDraft


class OutfitRequest(Material):
    person: LooksMaterial
    marks: list[ChosenMark]


class OutfitRequestSerialized(OutfitRequest):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {
            **_person_for_prompt(self.person),
            "体に残る跡": [{"部位": mark.feature.part, "見え方": mark.feature.look,
                            "ふだん服に隠れる": mark.feature.covered} for mark in self.marks],
            "由来の種類": list(constants.OUTFIT_SOURCES),
        }


class WornItemDraft(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="物の名(「灰色の外套」)")
    look: str = Field(description="今の物の姿。1文")
    origin: str = Field(description="その物がどこから来たか。1文")

    @field_validator("name", "look", "origin")
    @classmethod
    def _stripped(cls, value: str) -> str:
        return value.strip()


class OutfitDraft(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    source: str = Field(description="特徴を付けた由来の種類", json_schema_extra={"enum": list(constants.OUTFIT_SOURCES)})
    items: list[WornItemDraft] = Field(
        description=f"身に着けている物・人目に見える持ち物。{constants.WORN_ITEM_RANGE[0]}〜{constants.WORN_ITEM_RANGE[1]} 個")

    @field_validator("items")
    @classmethod
    def _filled(cls, value: list[WornItemDraft]) -> list[WornItemDraft]:
        return [item for item in value if item.name and item.look]


class OutfitCandidates(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    candidates: list[OutfitDraft] = Field(
        description=f"装いの候補。{constants.OUTFIT_CANDIDATE_COUNT} 個。由来の種類を重ねない")


class WornThing(BaseModel):
    """装いの物一つ(種別「装い」のスキル)。"""

    name: str
    look: str
    # 作者だけが読むスキルの本文に置く由来
    origin: str
    # 身に着けた(跡を負った)歳。分からなければ None
    age: int | None = None


class Looks(BaseModel):
    """由来から決めた跡と装い。"""

    marks: list[ChosenMark]
    outfit: OutfitDraft | None = None

    def worn(self) -> list[WornThing]:
        """人目に見える跡と、身に着けている物。"""
        return [*(WornThing(name=f"{mark.feature.part}の{mark.feature.kind}", look=mark.feature.look,
                            origin=mark.origin.event, age=mark.origin.age)
                  for mark in self.marks if not mark.feature.covered),
                *(WornThing(name=item.name, look=item.look, origin=item.origin)
                  for item in (self.outfit.items if self.outfit else []))]

    def history(self) -> list[HistoryItemDraft]:
        """跡を負った節目。由来の出来事には部位を書かせないので、どこにどう残ったかを書き添える。"""
        return [HistoryItemDraft(age=mark.origin.age, text=f"{mark.origin.event}{mark.feature.look}")
                for mark in self.marks]


def _weighted[Key](rng: random.Random, weights: dict[Key, int]) -> Key:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def _distinct_sources(drafts: list[OutfitDraft]) -> list[OutfitDraft]:
    """一覧の由来の種類に当たり、種類の重ならない候補(同じ種類は先の一つだけ)。"""
    picked: dict[str, OutfitDraft] = {}
    for draft in drafts:
        if draft.source in constants.OUTFIT_SOURCES and draft.source not in picked:
            picked[draft.source] = draft
    return list(picked.values())


def mark_origins(ai: AIClient, rng: random.Random, material: LooksMaterial, count: int) -> list[MarkOriginDraft]:
    """跡の残る由来から `count` 個までサイコロで選ぶ。跡の残る由来が無ければ空(跡を付けない)。"""
    drafts = ai.generate(
        "\n".join([OriginRequestSerialized.model_validate(material.model_dump()).model_dump_json(indent=2),
                   f"この人物の体に跡を残しうる由来の候補を挙げる。候補の数: {constants.MARK_ORIGIN_CANDIDATE_COUNT} 個まで"]),
        MarkOriginCandidates, system=_ORIGIN_SYSTEM, style_scope=StyleScope.CHARACTER)
    if drafts is None:
        return []
    marking = list({(draft.cause, draft.age, draft.event): draft for draft in drafts.candidates
                    if draft.leaves_mark and draft.event and draft.cause in constants.MARK_CAUSES
                    and draft.age <= material.age}.values())
    if not marking:
        logger.info(f"跡の残る由来が無いので、跡を付けない(由来の候補 {len(drafts.candidates)} 件)")
    return rng.sample(marking, min(count, len(marking)))


def mark_feature(ai: AIClient, rng: random.Random, material: LooksMaterial, origin: MarkOriginDraft,
                 taken_parts: list[str]) -> MarkFeatureDraft | None:
    """由来から負いうる部位と形の候補を出させ、サイコロで一つ選ぶ。得られなければ None。"""
    request = FeatureRequestSerialized(person=material, origin=origin, taken_parts=taken_parts)
    drafts = ai.generate(
        "\n".join([request.model_dump_json(indent=2),
                   f"この出来事で負った跡の部位と形の候補を出す。候補の数: {constants.MARK_FEATURE_CANDIDATE_COUNT}"]),
        MarkFeatureCandidates, system=_FEATURE_SYSTEM, style_scope=StyleScope.CHARACTER)
    if drafts is None:
        return None
    candidates = list({draft.part: draft for draft in drafts.candidates
                       if draft.part and draft.look and draft.kind in constants.MARK_KINDS
                       and draft.part not in taken_parts}.values())
    if not candidates:
        logger.warning(f"跡の部位と形の候補が得られなかった: {origin.event}")
        return None
    return rng.choice(candidates)


def marks(ai: AIClient, rng: random.Random, material: LooksMaterial) -> list[ChosenMark]:
    count = _weighted(rng, constants.MARK_COUNT_WEIGHTS)
    chosen: list[ChosenMark] = []
    for origin in mark_origins(ai, rng, material, count) if count else []:
        feature = mark_feature(ai, rng, material, origin, [mark.feature.part for mark in chosen])
        if feature is not None:
            chosen.append(ChosenMark(origin=origin, feature=feature))
    return chosen


def outfit(ai: AIClient, rng: random.Random, material: LooksMaterial, marks: list[ChosenMark]) -> OutfitDraft | None:
    request = OutfitRequestSerialized(person=material, marks=marks)
    drafts = ai.generate(
        "\n".join([request.model_dump_json(indent=2),
                   f"この人物の装いの候補を出す。候補の数: {constants.OUTFIT_CANDIDATE_COUNT}"]),
        OutfitCandidates, system=_OUTFIT_SYSTEM, style_scope=StyleScope.CHARACTER)
    if drafts is None:
        return None
    candidates = [draft for draft in _distinct_sources(drafts.candidates) if draft.items]
    if not candidates:
        logger.warning("装いの候補が得られなかった")
        return None
    return rng.choice(candidates)


def looks(ai: AIClient, rng: random.Random, material: LooksMaterial) -> Looks:
    drawn = marks(ai, rng, material)
    chosen = Looks(marks=drawn, outfit=outfit(ai, rng, material, drawn))
    logger.info("跡と装い:\n"
                + "".join(f"    {mark.feature.part}の{mark.feature.kind}({mark.origin.cause}、{mark.origin.age}歳): "
                          f"{mark.origin.event} / {mark.feature.look}\n" for mark in chosen.marks)
                + (f"    装い({chosen.outfit.source}):\n" if chosen.outfit else "")
                + "".join(f"      {item.name}: {item.look} / {item.origin}\n"
                          for item in (chosen.outfit.items if chosen.outfit else [])))
    return chosen
