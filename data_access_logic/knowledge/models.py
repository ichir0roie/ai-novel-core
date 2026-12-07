"""話の前に、登場人物がアイデアの呼び名・場所の来歴を知っているかを AI に決めさせる材料と出力。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_serializer

from data_access_logic.history_start import start_for_prompt
from data_access_logic.material import Material, Timestamp

RowKind = Literal["idea_history", "location_history"]


class KnowableRow(Material):
    """まだ知る相手に入っていない行。アイデアの呼び名なら `name` は呼び名、場所の来歴なら場所の名前。"""

    table: RowKind
    id: int
    name: str
    # アイデアの本質の名前と本文(作者だけが読む。秘密かどうかの見立てに使う)。場所の来歴には無い
    essence_name: str | None = None
    essence: str | None = None
    # アイデアの呼び名の受け止め方、場所の来歴の本文
    detail: str | None = None
    # 効く場所(最上位から)。空ならどこでも
    place: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None


class Residence(Material):
    place: str
    start: Timestamp | None = None
    end: Timestamp | None = None
    # 住み始めた・離れたときの年齢(生まれが分からなければ空)
    age_from: int | None = None
    age_to: int | None = None


class Judged(Material):
    """知っているかを決める人物と、その人物がまだ知る相手に入っていない行。"""

    character_id: int
    name: str | None = None
    age: int | None = None
    text: str | None = None
    # 話の時刻までの住まい。古い順
    residences: list[Residence]
    # 本人の来歴の直近の行(時期と本文)
    histories: list[str]
    rows: list[KnowableRow]


class KnowledgeTargets(Material):
    """話の時刻・場所と、登場人物ごとの決める行。行の無い人物は入れない。"""

    time: Timestamp
    place: str | None = None
    judged: list[Judged]


class JudgedSerialized(Judged):
    """AI に渡す形。行は番号で指させる(id は渡さない)。"""

    time: Timestamp
    place: str | None = None

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {
            "いま": {"時刻": start_for_prompt(self.time), "場所": self.place},
            "人物": {
                "名前": self.name, "年齢": self.age, "芯": self.text,
                "住まい(古い順)": [{"場所": row.place, "いつから": start_for_prompt(row.start), "いつまで": start_for_prompt(row.end),
                                    "その間の年齢": None if row.age_from is None else f"{row.age_from}〜{row.age_to}"}
                                   for row in self.residences],
                "直近の来歴": self.histories,
            },
            "行": [{"番号": number, "種類": "アイデアの呼び名" if row.table == "idea_history" else "場所の来歴",
                    "名前": row.name,
                    **({"本質の名前": row.essence_name, "本質(作者だけが読む)": row.essence}
                       if row.table == "idea_history" else {}),
                    "中身": row.detail, "効く場所": row.place,
                    "いつから": start_for_prompt(row.start), "いつまで": start_for_prompt(row.end)}
                   for number, row in enumerate(self.rows, start=1)],
        }


class Decision(BaseModel):
    number: int = Field(description="行の番号")
    known: bool = Field(description="この人物が、いまの時刻にこの行を知っているか")
    learned_at: str | None = Field(
        default=None,
        description="知っているなら、知った時刻。年/月/日 か、分からなければ年だけ。いまの時刻より後にしない。知らなければ空")


class KnowledgeDraft(BaseModel):
    decisions: list[Decision]


class NewKnower(BaseModel):
    table: RowKind
    row_id: int
    knower_id: int
    start: str


class KnowersForm(BaseModel):
    # 話の時刻。知った時刻はこれより後にしない
    time: Timestamp
    knowers: list[NewKnower]


class ResolvedKnowledge(Material):
    """足した知る相手の数と、決めた行の数(人物ごと)。"""

    added: int
    judged: int
