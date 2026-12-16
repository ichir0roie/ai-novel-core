#!/usr/bin/env python3
"""人物の体に残る跡(傷・欠損・歪み)と装いを、由来から決める。

一度に AI に決めさせると、立場から連想しやすい取り合わせ(兵なら顔の刀傷、職人なら前掛け)に毎回寄る。そこで、
1. 跡の数・形・部位は、サイコロで決める(`constants.MARK_COUNT_WEIGHTS` / `MARK_KIND_WEIGHTS` / `MARK_PARTS` / `LOST_PARTS`)
2. 跡ごとに、どの出来事でどう負ったかの由来の候補を、互いに違う由来の種類(`constants.MARK_CAUSES`)で
   `MARK_ORIGIN_CANDIDATE_COUNT` 個 AI に出させ、サイコロで一つ選ぶ。来歴に戦いがあれば、どの戦いでどう負ったかまで候補に書かせる
3. 装いは、参考文化・気候・生業の衣服を土台に、互いに違う由来の種類(`constants.OUTFIT_SOURCES`)で
   `OUTFIT_CANDIDATE_COUNT` 個 AI に出させ、サイコロで一つ選ぶ。選んだ跡を渡し、跡に合わせた身なりも由来の一つにできる
同じ部位・同じ形の跡でも由来の種類の数だけ分かれ、同じ文化の人物でも装いの特徴が由来の種類の数だけ分かれる。

跡の由来は来歴の節目に置く。人目に見える跡は、装いの物(種別「装い」のスキル)の一つにし、行は跡を負った年から始める。
服に隠れる跡は装いにせず、今の見え方も来歴の節目に書き添える。装いは身に着けている物ごとに一つの装いの物にし、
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

_MARK_SYSTEM = f"""\
人物1件の体に残る跡1つについて、どうしてそこに付いたかの由来の候補を出す。
跡の形と部位は、渡す「跡」のとおりにする(変えない)。
由来の種類は渡す一覧から選び、候補どうしで種類を重ねない。
人物の立場・生業から連想しやすい由来に寄せず、来歴・出身の土地・時代から考える。
来歴に戦い・事故・病などの出来事があれば、それを由来にする候補を入れ、どの戦い・出来事で、相手・得物・道具が何で、どう負ったかまで決める。
来歴に無い出来事を由来にする候補は、来歴と食い違わない歳と場所に置く。現在の歳より後には置かない。
event には、いつ・どこで何が起き、何で・どう負い、どう手当てしたか(しなかったか)を1〜2文で書く。
look には、今その跡がどう見えるか(大きさ・色・形・引きつれ・動きへの障り)を、由来と部位から来る具体で1文に書く。
「作者の指定」に跡の部位・由来が書かれていれば、それに従う。
{_PLACEHOLDER_NOTE}

{TIME_NOTE}"""

_OUTFIT_SYSTEM = f"""\
人物1件の、ふだんの装いの候補を出す。
装いは、出身の参考地域・参考文化・参考時代と、その土地の気候・生業から来る衣服を土台にし、そのうえで由来の種類一つから特徴を付ける。
由来の種類は渡す一覧から選び、候補どうしで種類を重ねない。
人物の立場・生業から連想しやすい身なりに寄せず、由来から考える。
items には、身に着けている物・人目に見える持ち物を、物ごとに一つずつ(髪の結い方・外套・腰の剣を一つにまとめない)書く。
物ごとの origin には、その物がどこから来たか(土地の慣わし・生業・来歴のどの出来事・誰から得たか)を1文で書く。
体に残る跡そのものは書かない(跡に合わせた身なりは書いてよい)。人に隠している物・印は書かない。
「作者の指定」に装いが書かれていれば、それに従う。
{_PLACEHOLDER_NOTE}

{TIME_NOTE}"""


class DrawnMark(BaseModel):
    """サイコロで決めた跡の形と部位。"""

    kind: str
    part: str
    # ふだん服に隠れる部位なら、見え方は外見でなく来歴に置く
    covered: bool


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


class MarkRequest(Material):
    person: LooksMaterial
    mark: DrawnMark


class MarkRequestSerialized(MarkRequest):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {
            **_person_for_prompt(self.person),
            "跡": {"形": self.mark.kind, "部位": self.mark.part,
                   "ふだん服に隠れる": self.mark.covered},
            "由来の種類": list(constants.MARK_CAUSES),
        }


class MarkOriginDraft(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    cause: str = Field(description="由来の種類", json_schema_extra={"enum": list(constants.MARK_CAUSES)})
    age: int = Field(ge=0, description="跡を負った歳")
    event: str = Field(description="跡を負った出来事。1〜2文")
    look: str = Field(description="今の跡の見え方。1文")

    @field_validator("event", "look")
    @classmethod
    def _stripped(cls, value: str) -> str:
        return value.strip()


class MarkOriginCandidates(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    candidates: list[MarkOriginDraft] = Field(
        description=f"由来の候補。{constants.MARK_ORIGIN_CANDIDATE_COUNT} 個。由来の種類を重ねない")


class ChosenMark(BaseModel):
    drawn: DrawnMark
    origin: MarkOriginDraft


class OutfitRequest(Material):
    person: LooksMaterial
    marks: list[ChosenMark]


class OutfitRequestSerialized(OutfitRequest):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {
            **_person_for_prompt(self.person),
            "体に残る跡": [{"部位": mark.drawn.part, "見え方": mark.origin.look,
                            "ふだん服に隠れる": mark.drawn.covered} for mark in self.marks],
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
        return [*(WornThing(name=f"{mark.drawn.part}の{mark.drawn.kind}", look=mark.origin.look, origin=mark.origin.event,
                            age=mark.origin.age) for mark in self.marks if not mark.drawn.covered),
                *(WornThing(name=item.name, look=item.look, origin=item.origin)
                  for item in (self.outfit.items if self.outfit else []))]

    def history(self) -> list[HistoryItemDraft]:
        """跡を負った節目。服に隠れる跡は、今の見え方も節目に書き添える(外見には出さないので)。"""
        return [HistoryItemDraft(age=mark.origin.age,
                                 text=mark.origin.event + (mark.origin.look if mark.drawn.covered else ""))
                for mark in self.marks]


def _weighted[Key](rng: random.Random, weights: dict[Key, int]) -> Key:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def drawn_marks(rng: random.Random) -> list[DrawnMark]:
    """跡の数・形・部位をサイコロで決める。同じ部位は二度選ばない。"""
    marks: list[DrawnMark] = []
    for _ in range(_weighted(rng, constants.MARK_COUNT_WEIGHTS)):
        kind = _weighted(rng, constants.MARK_KIND_WEIGHTS)
        parts = constants.LOST_PARTS if kind == "欠損" else constants.MARK_PARTS
        part, paired, covered = rng.choice([entry for entry in parts if entry[0] not in {mark.part for mark in marks}])
        marks.append(DrawnMark(kind=kind, part=f"{rng.choice(('左', '右'))}の{part}" if paired else part,
                               covered=covered))
    return marks


def _distinct[Draft: MarkOriginDraft | OutfitDraft](drafts: list[Draft], kinds: tuple[str, ...], key: str) -> list[Draft]:
    """一覧の種類に当たり、種類の重ならない候補(同じ種類は先の一つだけ)。"""
    picked: dict[str, Draft] = {}
    for draft in drafts:
        kind = getattr(draft, key)
        if kind in kinds and kind not in picked:
            picked[kind] = draft
    return list(picked.values())


def mark_origin(ai: AIClient, rng: random.Random, material: LooksMaterial, mark: DrawnMark) -> ChosenMark | None:
    """候補が得られなければ None(その跡は付けない)。"""
    request = MarkRequestSerialized(person=material, mark=mark)
    drafts = ai.generate(
        "\n".join([request.model_dump_json(indent=2),
                   f"この跡の由来の候補を出す。候補の数: {constants.MARK_ORIGIN_CANDIDATE_COUNT}"]),
        MarkOriginCandidates, system=_MARK_SYSTEM, style_scope=StyleScope.CHARACTER)
    if drafts is None:
        return None
    candidates = [draft for draft in _distinct(drafts.candidates, constants.MARK_CAUSES, "cause")
                  if draft.age <= material.age and draft.event and draft.look]
    if not candidates:
        logger.warning(f"跡の由来の候補が得られなかった: {mark.part}の{mark.kind}(AI の候補 {len(drafts.candidates)} 件"
                       f"、歳 {[draft.age for draft in drafts.candidates]}、今の歳 {material.age})")
        return None
    return ChosenMark(drawn=mark, origin=rng.choice(candidates))


def outfit(ai: AIClient, rng: random.Random, material: LooksMaterial, marks: list[ChosenMark]) -> OutfitDraft | None:
    request = OutfitRequestSerialized(person=material, marks=marks)
    drafts = ai.generate(
        "\n".join([request.model_dump_json(indent=2),
                   f"この人物の装いの候補を出す。候補の数: {constants.OUTFIT_CANDIDATE_COUNT}"]),
        OutfitCandidates, system=_OUTFIT_SYSTEM, style_scope=StyleScope.CHARACTER)
    if drafts is None:
        return None
    candidates = [draft for draft in _distinct(drafts.candidates, constants.OUTFIT_SOURCES, "source") if draft.items]
    if not candidates:
        logger.warning("装いの候補が得られなかった")
        return None
    return rng.choice(candidates)


def looks(ai: AIClient, rng: random.Random, material: LooksMaterial) -> Looks:
    marks = [chosen for mark in drawn_marks(rng) if (chosen := mark_origin(ai, rng, material, mark)) is not None]
    chosen = Looks(marks=marks, outfit=outfit(ai, rng, material, marks))
    logger.info("跡と装い:\n"
                + "".join(f"    {mark.drawn.part}の{mark.drawn.kind}({mark.origin.cause}、{mark.origin.age}歳): "
                          f"{mark.origin.event} / {mark.origin.look}\n" for mark in chosen.marks)
                + (f"    装い({chosen.outfit.source}):\n" if chosen.outfit else "")
                + "".join(f"      {item.name}: {item.look} / {item.origin}\n"
                          for item in (chosen.outfit.items if chosen.outfit else [])))
    return chosen
