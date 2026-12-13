from warnings import deprecated
from pydantic import BaseModel, ConfigDict, Field

from data_access_logic.knowers import KnowerRow
from data_access_logic.material import Form, Material, Timestamp
from db.schema import PersonalityLevel


class _ChildRow(Form):
    """人物の子の行(character_id は持たない)。入口の引数とレスポンスの両方に使う。
    `id` は読み出しで入る。配列で渡すときは、入れれば今ある行をその id で指し、空なら新しい行か、来歴は時刻、ほかは並びで当てる行
    (`db/child_lists.py`)。行を一つだけ足す・直す・消すなら、配列を渡さず行ごとの入口(`AppendCharacterParameter` など)を使う。"""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int | None = None


class CharacterParameterFields(Form):
    """期間ごとの行(`character_parameter`)の欄。行(`CharacterParameterRow`)と、一行の直し(`CharacterParameterChange`)が使う。"""

    start: Timestamp | None = None
    family_name: str | None = None
    sex: str | None = None
    height: float | None = None
    build: str | None = None
    first_person: str | None = None
    second_person: str | None = None
    third_person: str | None = None
    tone: str | None = None
    dialect: str | None = None
    sincerity: PersonalityLevel | None = None
    curiosity: PersonalityLevel | None = None
    proactivity: PersonalityLevel | None = None
    cooperativeness: PersonalityLevel | None = None
    sociability: PersonalityLevel | None = None
    emotional_expression: PersonalityLevel | None = None
    self_esteem: PersonalityLevel | None = None
    self_efficacy: PersonalityLevel | None = None
    stress_resilience: PersonalityLevel | None = None
    flexibility_of_values: PersonalityLevel | None = None
    sensitivity: PersonalityLevel | None = None
    imagination: PersonalityLevel | None = None
    self_control: PersonalityLevel | None = None
    attachment_anxiety: PersonalityLevel | None = None
    intimacy_avoidance: PersonalityLevel | None = None
    influence: PersonalityLevel | None = None
    appetite: PersonalityLevel | None = None
    sleep_drive: PersonalityLevel | None = None
    libido: PersonalityLevel | None = None


class CharacterParameterRow(_ChildRow, CharacterParameterFields):
    pass


class CharacterLocationRow(_ChildRow):
    location_id: int
    start: Timestamp | None = None
    end: Timestamp | None = None


class CharacterRoutineRow(_ChildRow):
    """人物モードで動かしていないときの決まった居場所。期間(start〜end)のあいだ、毎日 hour_from〜hour_to にいる。"""

    location_id: int
    hour_from: int = Field(ge=0)
    hour_to: int = Field(ge=0)
    text: str = ""
    start: Timestamp | None = None
    end: Timestamp | None = None


class _HistoryRow(_ChildRow):
    """来歴の行。"""


class CharacterHistoryRow(_HistoryRow):
    # 起きた時刻。出来事ごとに一行にする。空なら時期が決まっていない(話・出来事には渡さない)
    start: Timestamp | None = None
    # 効き終わる時刻(失った持ち物・忘れた記憶など)。この時刻からは話・出来事に渡さない。空なら終わりを限らない
    end: Timestamp | None = None
    # 持ち物・記憶・隠し事など。空なら起きた出来事。装いはスキル(種別「装い」)で持つ
    kind: str | None = None
    description: str
    # 知る相手。この相手だけが来歴を知る(本人も、入れなければ知らない)。渡さなければ、新しい行は本人だけ、
    # 今ある行はそのまま(`db/child_lists.py` の `replaced_histories`)
    knowers: list[KnowerRow] | None = None


class CharacterSkillHistoryRow(_HistoryRow):
    # 起きた時刻。出来事ごとに一行にする。空なら時期が決まっていない(話・人物役には渡さない)
    start: Timestamp | None = None
    # 効き終わる時刻(衰えた・手放した・別の行に移り変わったなど)。この時刻からは話・人物役に渡さない。空なら終わりを限らない
    end: Timestamp | None = None
    description: str
    # 知る相手。この相手だけが来歴を知る(本人も、入れなければ知らない)。渡さなければ、新しい行はスキルを持つ本人だけ、
    # 今ある行はそのまま(`db/child_lists.py` の `replaced_histories`)
    knowers: list[KnowerRow] | None = None


class CharacterRelationHistoryRow(_HistoryRow):
    # 起きた時刻。出来事ごとに一行にする。空なら時期が決まっていない(話・人物役には渡さない)
    start: Timestamp | None = None
    description: str


class CharacterHead(Material):
    id: int
    origin: str = "user"
    name: str | None = None
    kind: str
    main_character: bool
    story_id: int | None = None
    # この行と子の行の時刻を数える暦
    custom_stamp_id: int | None = None
    # 誕生は列を持たず、parameters の一番早く始まる行の start(`Character.start`)
    start: Timestamp | None = None
    # 没年
    end: Timestamp | None = None
    parameters: list[CharacterParameterRow]
    locations: list[CharacterLocationRow]


class CharacterRecord(CharacterHead):
    routines: list[CharacterRoutineRow] = []
    appearance: str | None = None
    # 人物の芯(経歴・立場・性格の説明)
    text: str | None = None
    meme: str | None = None
    principle: str | None = None
    plot: str | None = None
    # すべての来歴の行。話・出来事に渡すときは、その時刻までに起きた行だけに絞る(`histories_at`)
    histories: list[CharacterHistoryRow]


class CharacterLocationRecord(Material):
    id: int
    origin: str = "user"
    character_id: int | None = None
    location_id: int
    start: Timestamp | None = None
    end: Timestamp | None = None


class CharacterRelationRecord(Material):
    id: int
    origin: str = "user"
    character_1_id: int
    character_2_id: int
    relation: str
    called: str | None = None
    # この行と子の行の時刻を数える暦
    custom_stamp_id: int | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    # 関係の芯(時期を限らない)
    text: str
    # すべての来歴の行。話・人物役に渡すときは、その時刻までに起きた行だけに絞る(`cast.relations_at`)
    histories: list[CharacterRelationHistoryRow]
    # この関係を知る人物(character_1 本人のほか)
    knowers: list[KnowerRow] = []


class CharacterSkillRecord(Material):
    id: int
    origin: str = "user"
    character_id: int
    name: str
    # 「装い」なら身に着けている物。空なら技・術・技能
    kind: str | None = None
    # すべての来歴の行。話・人物役に渡すときは、その時刻までに起きた行だけに絞る(`skills.rows_at`)
    histories: list[CharacterSkillHistoryRow]
    # スキルの本質。作者だけが読む
    text: str


class CharacterSkillName(Material):
    id: int
    character_id: int
    name: str


class CharacterMotivationRecord(Material):
    id: int
    origin: str = "user"
    character_id: int
    # 思いが生まれた時刻(この時刻から効く)
    start: Timestamp
    # 果たした・消えた・強さが変わった時刻。空なら効いている
    end: Timestamp | None = None
    # 1〜5(`constants.MOTIVATION_STRENGTHS`)
    strength: int
    text: str


class CharacterNuanceRecord(Material):
    id: int
    origin: str = "user"
    character_id: int
    kind: str
    situation: str | None = None
    target_character_id: int | None = None
    text: str
    start: Timestamp | None = None
    end: Timestamp | None = None


# 人物モードの裁く段の応答(json schema として AI に渡すので、docstring を書くと description として AI に渡る)
class MotivationChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: int = Field(description="思いが生まれた・変わった・終わった人物の人物id。居合わせる人物の中からだけ選ぶ")
    motivation_id: int | None = Field(
        description="強さが変わった・言い直した・果たした・消えたモチベーションのid(その人物のモチベーションの中から)。"
                    "今のどの思いとも向きの違う、新しく生まれた思いだけ null")
    strength: int = Field(
        ge=0, le=5, description="この出来事のあとの強さ。1〜5。果たした・消えた・支えていた状況が無くなったなら 0")
    text: str | None = Field(
        description="新しく生まれた思いか、言い直した思いの内容(何をしたいか・なぜか・その思いを支えている今の状況)。"
                    "強さが変わっただけ・終わっただけなら null")


class GeneratedCharacter(Material):
    id: int
    name: str | None = None
    location_id: int


# 人物の居場所の移動。出来事・話の AI の応答と、居場所を書き換える入口(`MoveCharacters`)・レスポンスで使う
# (json schema として AI に渡すので、docstring を書くと description として AI に渡る)
class CharacterMove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: int = Field(description="住まい・拠点が変わった人物の人物id")
    location_id: int = Field(description="移動先の場所id")


class CharacterHistoryEntry(Material):
    """知る相手を直すために、行を id で指せる人物の来歴の行(`ReadKnowableRows`)。"""

    id: int
    character_id: int
    start: Timestamp | None = None
    kind: str | None = None
    description: str
    knowers: list[KnowerRow]


class CharacterSkillHistoryEntry(Material):
    """知る相手を直すために、行を id で指せるスキルの来歴の行(`ReadKnowableRows`)。"""

    id: int
    character_skill_id: int
    start: Timestamp | None = None
    description: str
    knowers: list[KnowerRow]


class CharacterSkillEntry(Material):
    """知る相手を直すために読む、スキルとその来歴の行(`ReadKnowableRows`)。スキルの本文は作者だけが読むので持たない。"""

    id: int
    name: str
    histories: list[CharacterSkillHistoryEntry]


class IdeaHistoryEntry(Material):
    """知る相手を直すために、行を id で指せるアイデアの履歴の行(`ReadKnowableRows`)。"""

    id: int
    idea_id: int
    location_id: int | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    name: str
    detail: str | None = None
    knowers: list[KnowerRow]


class LocationHistoryEntry(Material):
    """知る相手を直すために、行を id で指せる場所の来歴の行(`ReadKnowableRows`)。"""

    id: int
    location_id: int
    start: Timestamp | None = None
    description: str
    knowers: list[KnowerRow]


class KnowableRows(Material):
    # 人物を渡したときはその来歴とスキルの来歴、アイデアを渡したときはその履歴、場所を渡したときはその来歴だけが入る
    character_histories: list[CharacterHistoryEntry]
    character_skills: list[CharacterSkillEntry]
    idea_histories: list[IdeaHistoryEntry]
    location_histories: list[LocationHistoryEntry]


class KnownCharacterHistory(Material):
    id: int
    character_id: int


class KnownCharacterSkillHistory(Material):
    id: int
    # スキルを持つ人物(知識整理の木の、人物の行に印を付ける)
    character_id: int


class KnownIdeaHistory(Material):
    id: int
    idea_id: int


class KnownLocationHistory(Material):
    id: int
    location_id: int


class KnownRows(Material):
    """人物が知る相手の行(人物として直に入った行)を持つもの。場所として入った行は含まない(`ReadKnownRows`)。"""

    character_histories: list[KnownCharacterHistory]
    character_skill_histories: list[KnownCharacterSkillHistory]
    idea_histories: list[KnownIdeaHistory]
    location_histories: list[KnownLocationHistory]


@deprecated("character_speech は未使用。人物役に前のセリフを渡さなくなった(character/knowledge.py)")
class CharacterSpeechRow(Material):
    """人物が話で言ったセリフの行。"""

    id: int
    episode_id: int
    character_id: int
    # 話の本文の中で何番目のセリフか(0 から)
    position: int
    verbatim: str
    vivid: str
    vague: str


class BaseCharacterMatch(Material):
    """望む段階に近い素体の人物(`FindBaseCharacters`)。"""

    id: int
    name: str | None = None
    family_name: str | None = None
    sex: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    text: str | None = None
    meme: str | None = None
    principle: str | None = None
    # 軸の日本語の名 → 段階(決めていない軸は出さない)
    levels: dict[str, PersonalityLevel]
    # 望む段階との隔たりの和(段階一つぶんを 1 と数える。0 が全部一致)
    distance: int
    # 望む段階と一致した軸の日本語の名
    matched: list[str]
