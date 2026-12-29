from typing import Any

from pydantic import model_serializer

from data_access_logic import constants
from data_access_logic.character.histories import histories_for_prompt
from data_access_logic.character.record import CharacterHistoryRow, CharacterRelationHistoryRow
from data_access_logic.event.models import EventMaterial, EventSerialized
from data_access_logic.history_start import start_for_prompt
from data_access_logic.knowers import KnowerMaterial, secret_for_prompt
from data_access_logic.material import Material, Timestamp, reading_for_prompt
from db.schema import PersonalityLevel


class CharacterBase(Material):
    name: str | None = None
    reading: str | None = None
    kind: str
    # 人物の芯(経歴・立場・性格の説明)。いつの話・出来事にも渡す
    text: str | None = None


class CharacterWholeBase(CharacterBase):
    """知る相手に関わらず渡す、本文のすべての列。"""

    meme: str | None = None
    principle: str | None = None
    plot: str | None = None


class CharacterMaterial(CharacterWholeBase):
    id: int


class CharacterParameterValues(Material):
    """期間ごとの行を重ねて決めた、ある時刻の値(`data_access_logic/character/parameters.py`)。"""

    family_name: str | None = None
    sex: str | None = None
    height: float | None = None
    build: str | None = None
    appearance: str | None = None
    first_person: str | None = None
    second_person: str | None = None
    third_person: str | None = None
    tone: str | None = None
    dialect: str | None = None
    sincerity: PersonalityLevel = PersonalityLevel.NORMAL
    curiosity: PersonalityLevel = PersonalityLevel.NORMAL
    proactivity: PersonalityLevel = PersonalityLevel.NORMAL
    cooperativeness: PersonalityLevel = PersonalityLevel.NORMAL
    sociability: PersonalityLevel = PersonalityLevel.NORMAL
    emotional_expression: PersonalityLevel = PersonalityLevel.NORMAL
    self_esteem: PersonalityLevel = PersonalityLevel.NORMAL
    self_efficacy: PersonalityLevel = PersonalityLevel.NORMAL
    stress_resilience: PersonalityLevel = PersonalityLevel.NORMAL
    flexibility_of_values: PersonalityLevel = PersonalityLevel.NORMAL
    sensitivity: PersonalityLevel = PersonalityLevel.NORMAL
    imagination: PersonalityLevel = PersonalityLevel.NORMAL
    self_control: PersonalityLevel = PersonalityLevel.NORMAL
    attachment_anxiety: PersonalityLevel = PersonalityLevel.NORMAL
    intimacy_avoidance: PersonalityLevel = PersonalityLevel.NORMAL
    influence: PersonalityLevel = PersonalityLevel.NORMAL
    # 体の欲。どの行でも決めていなければ空で、人物モードが年齢から決める(`expansion/needs.py`)
    appetite: PersonalityLevel | None = None
    sleep_drive: PersonalityLevel | None = None
    libido: PersonalityLevel | None = None


PERSONALITY_LABELS = {
    "sincerity": "誠実性",
    "curiosity": "好奇心",
    "proactivity": "行動力",
    "cooperativeness": "協調性",
    "sociability": "社交性",
    "emotional_expression": "感情表現",
    "self_esteem": "自己肯定感",
    "self_efficacy": "自己効力感",
    "stress_resilience": "ストレス耐性",
    "flexibility_of_values": "価値観の柔軟性",
    "sensitivity": "感受性",
    "imagination": "想像力",
    "self_control": "自制心",
    "attachment_anxiety": "見捨てられ不安",
    "intimacy_avoidance": "親密さの回避",
}

# 段階で持つ軸すべて(性格に、立場の重さと体の欲を足す)。素体を並べる `FindBaseCharacters` が比べる
LEVEL_AXES = {**PERSONALITY_LABELS, "influence": "影響力", "appetite": "食欲", "sleep_drive": "睡眠欲", "libido": "性欲"}


def personality_for_prompt(parameters: CharacterParameterValues) -> dict[str, PersonalityLevel]:
    return {label: getattr(parameters, name) for name, label in PERSONALITY_LABELS.items()}


class RelationParty(Material):
    id: int
    name: str | None = None
    reading: str | None = None


class CharacterRelationLine(Material):
    """ある時刻に続いている(昔の関係なら、もう終わった)関係。`character_1` から見た `character_2` との関係。"""

    character_1: RelationParty
    character_2: RelationParty
    relation: str
    # character_1 が character_2 を知っている呼び名。空なら本当の名前で知っている
    called: str | None = None
    # 関係の芯(時期を限らない)
    text: str
    # その時刻までに起きた来歴(古い順。`cast.relations_at`)。先の時刻の行と、時期の決まっていない行は入らない
    histories: list[CharacterRelationHistoryRow]
    end: Timestamp | None = None


class CharacterAt(Material):
    """ある時刻での人物。"""

    age: int | None = None
    parameters: CharacterParameterValues
    # その時刻までに起きた来歴(`histories_at`)。先の時刻の行、終わった行と、年の決まっていない行は入らない
    histories: list[CharacterHistoryRow]


class HistoryMaterial(Material):
    """知る相手に関わらず読むスキルの来歴の行。"""

    start: Timestamp | None = None
    description: str
    # その時刻までに知った相手(`knowers.knowers_at`)
    knowers: list[KnowerMaterial]


class CharacterHistoryMaterial(HistoryMaterial):
    """知る相手に関わらず読む人物の来歴の行。"""

    # 持ち物・記憶・隠し事など。空なら起きた出来事
    kind: str | None = None


class CharacterSkillMaterial(Material):
    """知る相手に関わらず読むスキル。"""

    name: str
    # スキルの本質。人物役には渡さない
    text: str
    # その時刻までに起きた来歴(`skills.rows_at`)。知る相手に関わらずすべて
    histories: list[HistoryMaterial]


class CharacterSecrets(Material):
    """人物の来歴・スキルを、誰が知っているか。本文を書く Claude の材料に添える(`cast.secrets_at`)。"""

    # その時刻までに起きて、まだ終わっていない来歴(`histories.rows_at`)。知る相手に関わらずすべて
    histories: list[CharacterHistoryMaterial]
    # その時刻に身に着けている物(`skills.outfit_at`)。見た人に知れるので知る相手を添えない
    outfit: list[str]
    # その時刻に効いている来歴の行のあるスキル(持っていない・失ったスキルと、装いは入らない)
    skills: list[CharacterSkillMaterial]


def _dated_histories_for_prompt(histories: list[HistoryMaterial]) -> list[dict[str, Any]]:
    return [{"時期": start_for_prompt(history.start), "来歴": history.description,
             "秘密": secret_for_prompt(history.knowers)} for history in histories]


def _brief_histories(histories: list[CharacterHistoryMaterial]) -> list[CharacterHistoryMaterial]:
    # 筋に効くのは直近の出来事と今の持ち物などなので、古い出来事は渡さない
    events = [history for history in histories if history.kind is None]
    recent = {id(history) for history in events[-constants.EPISODE_BRIEF_HISTORY_LIMIT:]}
    return [history for history in histories if history.kind is not None or id(history) in recent]


def secrets_for_prompt(secrets: CharacterSecrets) -> dict[str, Any]:
    """`_sheet` の来歴を、直近の行と、秘密の行には誰だけが知るかを添えた形に置き換え、装いとスキルを足す。"""
    histories = _brief_histories(secrets.histories)
    return {
        "来歴(古い順)": [{"種別": history.kind, **line}
                       for history, line in zip(histories, _dated_histories_for_prompt(histories))],
        "装い": secrets.outfit,
        "スキル": [{"名前": skill.name, "本質": skill.text, "来歴(古い順)": _dated_histories_for_prompt(skill.histories)}
                 for skill in secrets.skills],
    }


class CastMaterial(CharacterAt):
    character: CharacterMaterial
    # 古い順
    recent_events: list[EventMaterial]


class MentionedMaterial(CharacterAt):
    """話に登場せず、プロット・本文に名前が出るだけの人物。"""

    character: CharacterMaterial


class CastCandidate(CharacterAt):
    """話の登場人物の候補。AI に id で選ばせる。"""

    character: CharacterMaterial


class NuanceLine(Material):
    """その時刻に効いている癖・思い込みの行。出来事・一日を記録する段に、増減で指せるよう id つきで渡す。"""

    id: int
    kind: str
    situation: str | None = None
    target: RelationParty | None = None
    text: str

    def for_prompt(self) -> dict[str, Any]:
        return {"癖・思い込みid": self.id, "種別": self.kind, "場面": self.situation,
                "相手": self.target.name if self.target is not None else None, "中身": self.text}


class ParticipantMaterial(CharacterAt):
    character: CharacterMaterial
    relations: list[CharacterRelationLine]
    # 新しい順。要約つき
    recent_events: list[EventMaterial]
    # その時刻に効いている癖と思い込み
    nuances: list[NuanceLine] = []


def _sheet(character: CharacterWholeBase, at: CharacterAt) -> dict[str, Any]:
    parameters = at.parameters
    return {
        "名前": character.name,
        **reading_for_prompt(character.reading),
        "種別": character.kind,
        "年齢": at.age,
        "名字": parameters.family_name,
        "性別": parameters.sex,
        "一人称": parameters.first_person,
        "二人称": parameters.second_person,
        "三人称": parameters.third_person,
        "口調": parameters.tone,
        "方言": parameters.dialect,
        "体格": parameters.build,
        "外見": parameters.appearance,
        "人物像": character.text,
        "ミーム": character.meme,
        "行動原理": character.principle,
        "筋書き": character.plot,
        "来歴(古い順)": histories_for_prompt(at.histories),
    }


def relations_for_prompt(relations: list[CharacterRelationLine]) -> list[dict[str, Any]]:
    return [
        {"誰から": relation.character_1.name, "誰へ": relation.character_2.name, "関係": relation.relation,
         **({"誰からの呼び名": relation.called} if relation.called else {}),
         "説明": relation.text,
         "来歴(古い順)": [{"時期": start_for_prompt(history.start), "来歴": history.description}
                         for history in relation.histories]}
        for relation in relations
    ]


class CastSerialized(CastMaterial):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    recent_events: list[EventSerialized]
    # その時刻に効いている癖と思い込み
    nuances: list[NuanceLine] = []

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {
            **_sheet(self.character, self),
            "癖と思い込み": [nuance.for_prompt() for nuance in self.nuances],
            "直近の出来事(古い順)": [event.model_dump() for event in self.recent_events],
        }


class MentionedSerialized(MentionedMaterial):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return _sheet(self.character, self)


class CastCandidateSerialized(CastCandidate):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        # 語り部は、話の時刻より先の筋(筋書き)も、来歴も読まない。人物のこれまでは、関わった話の本文から読む
        sheet = {key: value for key, value in _sheet(self.character, self).items()
                 if key not in ("筋書き", "来歴(古い順)")}
        return {"人物id": self.character.id, **sheet}


class CastingCandidate(Material):
    """登場人物の候補(結ぶかどうかを決めるだけの人物)。"""

    character: CharacterMaterial
    age: int | None = None


class CastingCandidateSerialized(CastingCandidate):
    """このセッションの Claude が読む形に整形する。結ぶかを決めるのに要る名前と人物像だけを渡す。"""

    @model_serializer
    def _for_claude(self) -> dict[str, Any]:
        return {"人物id": self.character.id, "名前": self.character.name, "種別": self.character.kind,
                "年齢": self.age, "人物像": self.character.text}


class ParticipantSerialized(ParticipantMaterial):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {
            "人物id": self.character.id,
            **_sheet(self.character, self),
            "性格": personality_for_prompt(self.parameters),
            "関係": relations_for_prompt(self.relations),
            "癖と思い込み": [nuance.for_prompt() for nuance in self.nuances],
            "直近の出来事(新しい順)": [EventSerialized.model_validate(event).model_dump()
                                   for event in self.recent_events],
        }
