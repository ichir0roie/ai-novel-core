import unicodedata
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, field_validator, model_serializer, model_validator

from data_access_logic import constants
from data_access_logic.knowers import KnowerMaterial
from data_access_logic.material import Material, Named, reading_for_prompt
from db.stamp import Stamp, StampError


class IdeaPeriodMaterial(Material):
    """履歴の行の効く期間。アイデアの効く時期は、本体ではなく履歴の行で持つ。"""

    start: Stamp | None = None
    end: Stamp | None = None


class IdeaMaterial(Material):
    id: int
    name: str
    # 本質の名前の読み。作中の呼び名(履歴の行)が本質の名前と違えば当たらない
    reading: str | None = None
    kind: str
    text: str | None = None
    parent_idea_id: int | None = None
    histories: list[IdeaPeriodMaterial] = []

    def started_at(self, time: Stamp) -> bool:
        """始まりの決まった履歴の行が `time` に掛かるか(`dictionary_query.idea_in_scope` と同じ決め方。場所は問わない)。"""
        return any(row.start is not None and row.start <= time and (row.end is None or row.end > time)
                   for row in self.histories)

    @property
    def first_start(self) -> Stamp | None:
        return min((row.start for row in self.histories if row.start is not None), default=None)


class IdeaHistoryMaterial(Material):
    idea_id: int
    name: str
    detail: str | None = None


def normalized(text: str | None) -> str:
    return unicodedata.normalize("NFKC", text or "").strip()


# kind を付けずに渡された語を、自動で足すときの種別
DEFAULT_KIND = "概念"


class IdeaDraft(Material):
    """下書きから挙げたアイデア。claude が渡すものも、AI が挙げたもの(`IdeaDraftByAI`)も、この形で扱う。
    既存のアイデアに当たらなければ、この中身で候補のアイデアとして足す。"""

    # 言い換え(前の `variants`)は持たない。言い換え・表記揺れは意味の近さ(埋め込み)で拾う
    keyword: str
    description: str = ""
    # 無ければ true(claude が自分で選んで渡した語は、固有の語として扱う)
    coined: bool = True
    kind: str = DEFAULT_KIND
    start: Stamp | None = None
    end: Stamp | None = None

    @field_validator("keyword", mode="before")
    @classmethod
    def _keyword(cls, value: Any) -> str:
        keyword = normalized(value if isinstance(value, str) else "")
        if not keyword:
            raise ValueError("keyword が空")
        return keyword

    @field_validator("description", mode="before")
    @classmethod
    def _description(cls, value: Any) -> str:
        return value.strip() if isinstance(value, str) else ""

    @field_validator("coined", mode="before")
    @classmethod
    def _coined(cls, value: Any) -> bool:
        return value is not False

    @field_validator("kind", mode="before")
    @classmethod
    def _kind(cls, value: Any) -> str:
        return normalized(value if isinstance(value, str) else "") or DEFAULT_KIND

    @field_validator("start", "end", mode="before")
    @classmethod
    def _stamp(cls, value: Any) -> Stamp | None:
        try:
            return Stamp.parse(value)
        except (StampError, TypeError):
            return None

    @model_validator(mode="after")
    def _consistent(self) -> "IdeaDraft":
        if self.start is not None and self.end is not None and self.end <= self.start:
            self.end = None
        return self


def unique_ideas(ideas: list[IdeaDraft]) -> list[IdeaDraft]:
    found: dict[str, IdeaDraft] = {}
    for idea in ideas:
        found.setdefault(idea.keyword, idea)
    return list(found.values())


# AI には時期を文字列で書かせ、`IdeaDraft` のバリデータで `Stamp` に読む
_StampText = Annotated[Stamp | None, WithJsonSchema({"anyOf": [{"type": "string"}, {"type": "null"}]})]


class IdeaDraftByAI(IdeaDraft):
    # AI にはすべての欄を書かせる。整え方は `IdeaDraft` のバリデータのまま
    model_config = ConfigDict(extra="forbid")

    keyword: str = Field(description="語")
    description: str = Field(description="この文の中でその語が何を指しているかの一文")
    coined: bool = Field(description="その語がこの世界・作品に固有の語(作中の呼び名・造語・固有の技術や制度の名)なら true、一般の語なら false")
    kind: str = Field(description="その語の種別。「技術」「制度」「概念」「呼称」「現象」「施設」「時代」などの短い語で一つ")
    start: _StampText = Field(description=(
        "その事柄がこの世界に現れた(作られた・始まった・そう呼ばれ始めた)時期。"
        "文の時刻と文の中身から、ある程度はっきり言えるときだけ「年」か「年/月/日」で書く。はっきり言えなければ null"))
    end: _StampText = Field(description="その事柄が終わった・廃れた・そう呼ばれなくなった時期。文から分かるときだけ start と同じ形で書き、分からなければ null")


class IdeaDraftsByAI(BaseModel):
    # json schema として AI に渡すので、docstring を書くと description として AI に渡る
    model_config = ConfigDict(extra="forbid")

    ideas: list[IdeaDraftByAI] = Field(description="設定資料と照らし合わせる語。0〜8 件")

    @field_validator("ideas", mode="before")
    @classmethod
    def _without_blank_keyword(cls, value: Any) -> Any:
        # keyword が空白だけの語は、応答ごと捨てずにその語だけを落とす
        if not isinstance(value, list):
            return value
        return [idea for idea in value
                if not (isinstance(idea, dict) and isinstance(idea.get("keyword"), str) and not normalized(idea["keyword"]))]


class RelatedIdeaMaterial(Material):
    idea: IdeaMaterial
    # その場所・時代で使う呼び名(`alias.called` が選んだ行)。無ければ本質の名前で呼ぶ
    history: IdeaHistoryMaterial | None = None


class IdeaHistoryWholeMaterial(Material):
    """知る相手に関わらず読む履歴の行。"""

    # 効く場所。空ならどこでも
    location: Named | None = None
    start: Stamp | None = None
    end: Stamp | None = None
    name: str
    detail: str | None = None
    # その時刻までに知った相手(`knowers.knowers_at`)
    knowers: list[KnowerMaterial]


class WholeIdeaMaterial(RelatedIdeaMaterial):
    """知る相手に関わらず読むアイデア。語り部と本文を書く Claude の材料(`whole.whole_ideas_at`)。"""

    # その時刻までに始まった履歴の行。場所・終わり・知る相手を問わない
    histories: list[IdeaHistoryWholeMaterial]


def idea_for_prompt(related: RelatedIdeaMaterial, with_text: bool) -> dict[str, Any]:
    """本文(本質)は、語り部と、話を書くセッションの Claude の材料にだけ載せ(`with_text`)、AI の生成には渡さない。"""
    idea, history = related.idea, related.history
    name = history.name if history else idea.name
    shown: dict[str, Any] = {
        "名前": name,
        **reading_for_prompt(idea.reading if name == idea.name else None),
        "種類": idea.kind,
        "作中での受け止め方": history.detail if history else None,
    }
    if with_text:
        text = idea.text or ""
        if len(text) > constants.IDEA_CONTEXT_LETTERS:
            text = text[:constants.IDEA_CONTEXT_LETTERS] + "…"
        shown["内容"] = text
    return shown


def whole_idea_for_prompt(whole: WholeIdeaMaterial) -> dict[str, Any]:
    return {
        **idea_for_prompt(whole, with_text=True),
        "履歴(古い順)": [
            {"呼び名": history.name, "受け止め方": history.detail,
             "効く場所": None if history.location is None else history.location.name,
             "始まり": None if history.start is None else str(history.start),
             "終わり": None if history.end is None else str(history.end)}
            for history in whole.histories],
    }


class QueryVectors(BaseModel):
    """探す語ごとの問いのベクトル(語と同じ順)と、作ったモデル。流れ・画面の SSR が作って db の段・入口に渡す
    (`data_access_logic/flows/embedding.py`)。無ければ名前の一致だけで探す。"""

    model: str
    vectors: list[list[float]]


class NearIdea(BaseModel):
    """既にあるアイデアに名前で結べなかった語と、意味の近いアイデア(同じ呼び出しで先に足した候補も)。
    作者が `MergeIdea` で畳むかを決める。`similarity` はその語自身の近さ。"""

    keyword: str
    idea_id: int
    name: str
    similarity: float


class IdeaContextMaterial(Material):
    # 下書きの語が当たったアイデア
    hits: list[IdeaMaterial]
    # どのアイデアにも当たらなかった造語から足したアイデア
    candidates: list[IdeaMaterial]
    # 清書に渡す。hits(時期の決まったもの)とその上位
    related: list[RelatedIdeaMaterial]
    # 語が名前で当たったアイデア(知る相手を足してよい当たり)
    bound: list[IdeaMaterial] = []
    near: list[NearIdea] = []


class IdeaContextSerialized(IdeaContextMaterial):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> list[dict[str, Any]]:
        return [idea_for_prompt(related, with_text=False) for related in self.related]


class IdeaHit(Material):
    """当たったアイデアと、当たり方の強さ・当たった語。"""

    idea: IdeaMaterial
    score: float
    keywords: list[str]
    # 名前・呼び名に入っていた語(`keywords` の一部)
    bound: list[str] = []
    # 意味の近さで当たった語ごとの近さ(`keywords` の一部)。埋め込みで比べなければ空
    similarities: dict[str, float] = {}

    @property
    def similarity(self) -> float | None:
        """当たった語のうち一番高い近さ。"""
        return max(self.similarities.values(), default=None)
