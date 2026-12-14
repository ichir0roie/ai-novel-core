"""話・プロットに出てきたアイデアの呼び名・場所の来歴のうち、登場人物が知ったものを AI に挙げさせる材料と出力。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from data_access_logic.history_start import start_for_prompt
from data_access_logic.material import Material, Timestamp

RowKind = Literal["idea_history", "location_history"]


class KnowableRow(Material):
    """話・プロットに出てきた行。アイデアの呼び名なら `name` は呼び名、場所の来歴なら場所の名前。"""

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
    # もう知る相手に入っている登場人物の id
    knower_ids: list[int] = []


class Residence(Material):
    place: str
    start: Timestamp | None = None
    # 離れた時刻。空ならいまも住む
    end: Timestamp | None = None


class CastMember(Material):
    """登場人物。前から知っていたかを読む手がかりに、年齢・芯・住まいの移り変わりを添える。"""

    character_id: int
    name: str | None = None
    age: int | None = None
    text: str | None = None
    # いまの時刻までの住まい。古い順
    residences: list[Residence] = []


class KnowledgeTargets(Material):
    """話・プロットの終わりの時刻・場所・起きたことと、登場人物と、出てきた行(登場人物みながもう知る行は入れない)。"""

    time: Timestamp
    place: str | None = None
    happened: str
    cast: list[CastMember]
    rows: list[KnowableRow]

    # model_serializer にしない: web のセッションでは段の出力として API を往復し、受ける側がこの欄で読み直す
    def for_prompt(self) -> dict[str, Any]:
        names = {member.character_id: member.name for member in self.cast}
        return {
            "いま": {"時刻": start_for_prompt(self.time), "場所": self.place},
            "起きたこと": self.happened,
            "人物": [{"番号": number, "名前": member.name, "年齢": member.age, "芯": member.text,
                      "住まい(古い順)": [{"場所": row.place, "いつから": start_for_prompt(row.start),
                                         "いつまで": start_for_prompt(row.end)} for row in member.residences]}
                     for number, member in enumerate(self.cast, start=1)],
            "行": [{"番号": number, "種類": "アイデアの呼び名" if row.table == "idea_history" else "場所の来歴",
                    "名前": row.name,
                    **({"本質の名前": row.essence_name, "本質(作者だけが読む)": row.essence}
                       if row.table == "idea_history" else {}),
                    "中身": row.detail, "効く場所": row.place,
                    "いつから": start_for_prompt(row.start), "いつまで": start_for_prompt(row.end),
                    "もう知っている人物": [names[knower_id] for knower_id in row.knower_ids]}
                   for number, row in enumerate(self.rows, start=1)],
        }


class Learned(BaseModel):
    character: int = Field(description="人物の番号")
    row: int = Field(description="行の番号")
    learned_at: str | None = Field(
        default=None, description="知った時刻。年/月/日 か、分からなければ年だけ。空ならいまの時刻")


class LearnedDraft(BaseModel):
    learned: list[Learned]


class KnowledgeScope(BaseModel):
    """話かプロットの、どちらか一つ。"""

    episode_id: int | None = None
    plot_id: int | None = None


class NewKnower(BaseModel):
    table: RowKind
    row_id: int
    knower_id: int
    start: str


class KnowersForm(BaseModel):
    # 話・プロットの終わりの時刻。知った時刻はこれより後にしない
    time: Timestamp
    knowers: list[NewKnower]


class ResolvedKnowledge(Material):
    """足した知る相手の数と、出てきた行の数。"""

    added: int
    rows: int
