"""人物がある時刻に知ることのできるデータ(人物役が自分で読む材料)と、会った相手から見て分かること。

人物役には年の数を渡さない(作中の暦は db の年と桁が違い、年の数そのものが筋の外の手がかりになる)。
今の時刻は月日・時間帯・時で(「いま」)、物事の古さは、その時刻からの隔たりを人物の暦の単位一つで渡す(`time_sense.py`)。
来歴・履歴の行は隔たりと本文をつないだ一文(「3日前、〜」「2週間前、〜」「5年前、〜」)にし、持ち物・記憶・隠し事のような
今も続いている種別付きの行は「3年前から、持ち物: 〜」と言う。

- 人物の来歴(持ち物・記憶・隠し事も種別付きの行)・スキルの来歴・アイデアの履歴・場所の来歴は、知る相手(`KnowerMixin`)に
  当たる行だけ。アイデアの履歴と場所の来歴の知る相手は、話の前に AI が登場人物ごとに決めて足す(`data_access_logic/knowledge/`)。
- 行はその時刻までに起きたものだけ(人物・スキルの来歴は `end` を過ぎた行も外す)。期間・知った時刻の始まりが空の行
  (アイデアの履歴・関係・知る相手)は、いつからか決まっていないので渡さない。
- 本人の来歴は、字数の上限(`_HISTORY_LETTERS`)を越えた分を省く。種別付きの行・新しい行・場面に関わる行を残し、省いた件数を添える。
- アイデア・スキルの本文と場所の説明(`text`)は渡さない。人物が知るのは、アイデアの履歴(作中の呼び名と
  受け止め方)、スキルの名前と来歴の行だけ。
- アイデアはすべて渡すと多すぎるので、はじめはプロットに名前(本質の名前か知っている呼び名)が出るものだけ。番の知らせに出た語は、
  人物役が `known_ideas_by_words` で引く。
- 装いは種別「装い」のスキルで持ち、見た人にそのまま知れるので、見た目(`skills.worn_at`)に入れ、スキルの一覧には入れない。
  物ごとに、物の名前(スキルの名前)・今の姿(効いている一番新しい行)・いつから身に着けているか(`skills.worn_since`)を渡す。
- 関係(`character_relation`)は、本人から見た行(`character_1` が本人)と、知る相手に本人が入っている行だけ。相手から本人への
  行(相手の胸の内)も、知る相手に入っていなければ渡さない。
- 終わった関係(`end` を過ぎた行)は「昔の関係」に分け、その場にいる相手と、プロットに名前の出る相手の分だけ渡す。すべて渡すと多すぎるので、
  ほかの相手は、人物役が `known_ideas_by_words` で名前から引く。
  人物モードは引く道具を持たないので、昔の相手が目の前に初めて来たときに、その人物の外見・芯・来歴と一緒に渡す(`known_characters_of`)。
- 人物の範囲は本人と、その時刻に本人の知っている関係のある人物。本人には外見・芯・ミーム・行動原理・性格を、関係のある人物には
  外見と芯を渡し、plot はだれにも渡さない。話を渡したときは、関係のある人物の外見・芯・来歴をその話の登場人物・名前だけ出る人物の分だけ
  渡す(場にいない人物は関係の行の名前と間柄で足りる)。初対面の相手は、語り部が見た目(`appearance_of`)を差分で伝える。
- 本人が前の話で言ったセリフは渡さない。前の言い回しを渡すと、人物役が口調の欄と書き方よりも前のセリフに
  寄せて、言いよどみ・口癖が話ごとに濃くなる。何を言ったかは、居合わせた話の要約と出来事で覚える。
- 本人が居合わせた出来事(`event_character` に本人がいる行)は、その時刻までのものを新しいほうから
  `constants.KNOWLEDGE_EVENT_LIMIT` 件、古い順に渡す。新しい `constants.KNOWLEDGE_EVENT_TEXT_COUNT` 件は本文で、それより前は要約で。
  話の外で人物が交わした会話(スキル `character-scenes`)を、話の中の人物役が覚えているようにするため。居合わせたので知る相手では絞らない。
- 本人のモチベーション(`character_motivation`)は、その時刻に効いている行と、もう終わった行を合わせて強い順に
  `constants.KNOWLEDGE_MOTIVATION_LIMIT` 件まで渡し、終わった行は昔のモチベーションに分ける。強さが変わっただけで終えた行は、
  同じ中身の効いている行があるので昔に入れない。本人の内心なので、知っている人物には渡さない。人物モードは別に渡す。
- 本人が登場人物だった前の話(演じている話は除く)は、その時刻までに終わったものを新しいほうから
  `constants.KNOWLEDGE_EPISODE_LIMIT` 件、古い順に、話の要約(`episode_summary`)で渡す。話の中でしたことの流れは来歴に
  積まず、この要約で覚える。要約は場面ごとに居合わせた人物を書いてあり、人物役は自分のいた場面だけを覚えているものとして読む。
- 本人の癖(場面と振る舞いの組)と思い込み(`character_nuance`)は、その時刻に効いている行を本人にだけ渡す。性格の段階より
  細かい振る舞いの決まりで、本人が自覚していなくても演じる側は知る。
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import Field, model_serializer
from sqlalchemy import false, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from data_access_logic import constants
from data_access_logic.character import skills
from data_access_logic.character.cast import age_at, relations_at
from data_access_logic.character.models import (
    CharacterParameterValues, CharacterRelationLine, NuanceLine, RelationParty, personality_for_prompt,
)
from data_access_logic.character.nuances import nuances_at
from data_access_logic.character.parameters import parameters_at
from data_access_logic.character.time_sense import TimeSense
from data_access_logic.episode.episode_memory import past_episodes_select
from data_access_logic.history_start import by_start
from data_access_logic.idea.models import normalized
from data_access_logic.material import Material, Timestamp, reading_for_prompt
from data_access_logic.query import common_query
from data_access_logic.query.period import alive_at, dated_alive_at, dated_ended_at
from data_access_logic.social_group import membership
from db.schema import (
    Character, CharacterHistory, CharacterMotivation, CharacterRelation, CharacterSkill, CharacterSkillHistory, Episode,
    Event, IdeaHistory, IdeaHistoryKnower, KnowerMixin, LocationHistory, LocationHistoryKnower, NuanceKind, Plot,
    SocialGroup, SocialGroupMember, SocialGroupNorm, SocialGroupNormCharacter, SocialGroupParent, SocialGroupTie,
    SocialGroupView,
)
from db.stamp import Calendar, Stamp, active_calendar


@dataclass(frozen=True)
class Viewer:
    """知る側の人物と、知ることを読む時刻。"""

    character_id: int
    time: Stamp


def knowing_time(s: Session, episode_id: int | None, time: Stamp | str | None) -> Stamp:
    """人物が知ることを読む時刻。渡された時刻、無ければ話の時刻。"""
    stamp = Stamp.parse(time)
    if stamp is not None:
        return stamp
    if episode_id is None:
        raise ValueError("話か時刻のどちらかが要る")
    start = common_query.get_row(s, Episode, episode_id).start
    if start is None:
        raise ValueError(f"話 id={episode_id} に時刻が無い")
    return start


def knows(knowers: Sequence[KnowerMixin], viewer: Viewer) -> bool:
    """知った時刻の決まっていない相手は、まだ知らないものとする。"""
    return any(knower.knower_id == viewer.character_id and knower.start is not None and knower.start <= viewer.time
               for knower in knowers)


class KnownName(Material):
    name: str
    # 呼び名がアイデアの本質の名前と同じときだけ、その読み
    reading: str | None = None
    detail: str | None = None


class KnownHistory(Material):
    start: Timestamp | None = None
    # 人物の来歴の種別(装い・持ち物など)。スキル・場所の来歴には無い
    kind: str | None = None
    description: str


class KnownSkill(Material):
    name: str
    # 知っている来歴の行
    histories: list[KnownHistory]


class KnownPlace(Material):
    name: str | None = None
    reading: str | None = None
    # 知っている来歴の行
    histories: list[KnownHistory]


def known_histories(
    rows: Sequence[CharacterHistory | CharacterSkillHistory | LocationHistory], viewer: Viewer,
) -> list[KnownHistory]:
    known = [row for row in rows if row.covers(viewer.time) and knows(row.knowers, viewer)]
    return [KnownHistory.model_validate(row) for row in sorted(known, key=by_start)]


# 本人の来歴を渡す字数の上限と、そのうち新しい行のために先に取る分。来歴は話ごとに増え続けるので、越えた分は古い行から省く
_HISTORY_LETTERS = 30_000
_RECENT_HISTORY_LETTERS = 15_000


def _trimmed_histories(histories: list[KnownHistory], related: Callable[[str], bool]) -> tuple[list[KnownHistory], int]:
    """上限に収めた来歴(古い順のまま)と、省いた数。今も続く物事(種別付きの行)と時期の決まっていない行はいつも残し、
    残りは新しい行、場面に関わる古い行(`related`)、そのほかの古い行の順に入れる。"""
    if sum(len(history.description) for history in histories) <= _HISTORY_LETTERS:
        return histories, 0
    kept = {i for i, history in enumerate(histories) if history.kind is not None or history.start is None}
    used = sum(len(histories[i].description) for i in kept)
    newest_first = [i for i in reversed(range(len(histories))) if i not in kept]
    related_first = sorted(newest_first, key=lambda i: not related(histories[i].description))
    for limit, order in ((_RECENT_HISTORY_LETTERS, newest_first), (_HISTORY_LETTERS, related_first)):
        for i in order:
            if i in kept:
                continue
            letters = len(histories[i].description)
            if used + letters > limit:
                break
            kept.add(i)
            used += letters
    return [history for i, history in enumerate(histories) if i in kept], len(histories) - len(kept)


def _history_line(sense: TimeSense, now: Stamp, start: Stamp | None, description: str, kind: str | None = None) -> str:
    """隔たりと本文を一文につなぐ(「3日前、〜」)。種別付きの行は今も続いている物事なので、いつからかで言い、種別を本文の頭に付ける
    (「3年前から、持ち物: 〜」)。"""
    if start is None:
        return description if kind is None else f"{kind}: {description}"
    if kind is None:
        return f"{sense.ago(start, now)}、{description}"
    return f"{sense.since(start, now)}、{kind}: {description}"


def _span(sense: TimeSense, now: Stamp, start: Stamp, end: Stamp | None) -> str:
    """何か月も続いた話を、始まりの隔たりだけで言うと、最後の場面までそのころのことになる。"""
    began, ended = sense.ago(start, now), None if end is None else sense.ago(end, now)
    return began if ended in (None, began) else f"{began}〜{ended}"


def _histories_for_prompt(histories: list[KnownHistory], sense: TimeSense, now: Stamp) -> list[str]:
    return [_history_line(sense, now, history.start, history.description, history.kind) for history in histories]


def _skills_for_prompt(known: list[KnownSkill], sense: TimeSense, now: Stamp) -> list[dict[str, Any]]:
    return [{"名前": skill.name, "来歴(古い順)": _histories_for_prompt(skill.histories, sense, now)} for skill in known]


def _relations_for_prompt(
    relations: list[CharacterRelationLine], sense: TimeSense, now: Stamp, viewer_id: int,
    present_ids: frozenset[int] | None = None,
) -> list[dict[str, Any]]:
    """`present_ids` を渡すと、その場にいない相手との行は来歴を落とす(名前・間柄・説明は、知り合いの印として残す)。"""
    aliases = aliases_of(relations, viewer_id)

    def present(relation: CharacterRelationLine) -> bool:
        return present_ids is None or _partner(relation, viewer_id).id in present_ids

    return [
        {**_relation_head(relation, aliases, viewer_id),
         **(_relation_histories(relation, sense, now) if present(relation) else {})}
        for relation in relations
        # 呼び名でしか知らない相手から見た関係の行は、相手の本当の名前と内側を明かすので渡さない
        if relation.character_1.id not in aliases
    ]


def _partner(relation: CharacterRelationLine, viewer_id: int) -> RelationParty:
    return relation.character_2 if relation.character_1.id == viewer_id else relation.character_1


def _relation_head(relation: CharacterRelationLine, aliases: dict[int, str], viewer_id: int) -> dict[str, Any]:
    return {"誰から": relation.character_1.name, "誰へ": aliases.get(relation.character_2.id, relation.character_2.name),
            **({"誰への読み": relation.character_2.reading}
               if relation.character_2.reading and relation.character_2.id not in {viewer_id, *aliases} else {}),
            "関係": relation.relation, "説明": relation.text}


def _relation_histories(relation: CharacterRelationLine, sense: TimeSense, now: Stamp) -> dict[str, Any]:
    return {"来歴(古い順)": [_history_line(sense, now, history.start, history.description) for history in relation.histories]}


@dataclass(frozen=True)
class _PastRelation:
    partner_id: int
    # 相手の本当の名前と、本人が知っている名前(呼び名でしか知らなければ呼び名)
    name: str | None
    called: str | None
    line: dict[str, Any]


def _past_relations(s: Session, character: Character, time: Stamp, current: list[CharacterRelationLine]) -> list[_PastRelation]:
    """`time` までに終わった関係のうち、本人が知っている行。`current` は続いている関係。"""
    past, sense = relations_at(s, [character], time, dated_ended_at, character.id), TimeSense.current()
    aliases = _aliases_with_past(current, past, character.id)
    found = []
    for relation in past:
        partner = _partner(relation, character.id)
        # 呼び名でしか知らない相手から見た行は渡さない(`_relations_for_prompt`)
        if relation.character_1.id in aliases or relation.end is None:
            continue
        found.append(_PastRelation(
            partner.id, partner.name, aliases.get(partner.id, partner.name),
            {**_relation_head(relation, aliases, character.id), "いつ終わった": sense.ago(relation.end, time),
             **_relation_histories(relation, sense, time)}))
    return found


def aliases_of(relations: Sequence[CharacterRelationLine | CharacterRelation], viewer_id: int) -> dict[int, str]:
    """`viewer_id` の人物が呼び名(`called`)でしか知らない相手の id と、その呼び名。"""
    return {_party_id(relation, 2): relation.called for relation in relations
            if _party_id(relation, 1) == viewer_id and relation.called}


def _aliases_with_past(
    current: Sequence[CharacterRelationLine | CharacterRelation], past: Sequence[CharacterRelationLine | CharacterRelation],
    viewer_id: int,
) -> dict[int, str]:
    """`aliases_of` に、もう終わった関係の呼び名も数える。ほかの行で本当の名前を知っていれば、昔の呼び名は数えない。"""
    named = {_party_id(relation, 2) for relation in [*current, *past]
             if _party_id(relation, 1) == viewer_id and not relation.called}
    return ({id_: name for id_, name in aliases_of(past, viewer_id).items() if id_ not in named}
            | aliases_of(current, viewer_id))


def _party_id(relation: CharacterRelationLine | CharacterRelation, side: int) -> int:
    if isinstance(relation, CharacterRelation):
        return relation.character_1_id if side == 1 else relation.character_2_id
    return relation.character_1.id if side == 1 else relation.character_2.id


class WornItem(Material):
    """身に着けている物一つ。"""

    # 物の名前(装いのスキルの名前)
    name: str
    # 今の姿(効いている一番新しい来歴の行の文)
    description: str
    # 身に着け始めた時刻(`skills.worn_since`)
    start: Timestamp | None = None


class AppearanceSerialized(Material):
    """会った相手から見て分かること(名前と年齢は入れない。長命の種族では実の歳が見た目と合わず、数を渡すと正体が知れる)。
    ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    kind: str
    parameters: CharacterParameterValues
    # その時刻に身に着けている物(身に着けた順)
    outfit: list[WornItem] = []
    # 見た時刻と、隔たりを数える暦(組み立てたときの文脈の暦。dump するときの文脈に左右されない)
    time: Stamp
    calendar: Calendar | None = Field(default_factory=active_calendar)

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        parameters, sense = self.parameters, TimeSense(self.calendar)
        return {"種別": self.kind, "性別": parameters.sex, "背丈": parameters.height,
                "体格": parameters.build,
                "装い": [{"物": item.name, "姿": item.description,
                          "いつから": None if item.start is None else sense.ago(item.start, self.time)}
                         for item in self.outfit],
                "外見": parameters.appearance}


def appearance_of(s: Session, character: Character, time: Stamp,
                  owned: Sequence[CharacterSkill] | None = None) -> AppearanceSerialized:
    """`owned` は先に読んだその人物のスキル(`skills.skills_by_character`)。"""
    outfit = [WornItem(name=skill.name, description=rows[-1].description, start=skills.worn_since(skill, rows))
              for skill, rows in skills.worn_at(s, character, time, owned)]
    return AppearanceSerialized(kind=character.kind, parameters=parameters_at(character, time), outfit=outfit,
                                time=time)


class KnownSelf(Material):
    id: int
    name: str | None = None
    reading: str | None = None
    age: int | None = None
    looks: AppearanceSerialized
    text: str | None = None
    meme: str | None = None
    principle: str | None = None
    histories: list[KnownHistory]
    # 長くなりすぎるので `histories` から省いた、古い来歴の数
    omitted_histories: int = 0
    skills: list[KnownSkill]
    # その時刻に効いている癖と思い込み(癖 → 思い込み、始まりの古い順)
    nuances: list[NuanceLine] = []


class KnownCharacter(Material):
    id: int
    name: str | None = None
    reading: str | None = None
    looks: AppearanceSerialized
    text: str | None = None
    histories: list[KnownHistory]
    skills: list[KnownSkill]
    # 相手の所属のうち、見る人物が知っているもの(「群れの名: 役」)
    groups: list[str] = []
    # もう終わった関係。人物モードが目の前に来た人物について渡すときだけ入れる(`ReadKnowledge` は「昔の関係」にまとめて渡す)
    past_relations: list[dict[str, Any]] = []


class KnownNorm(Material):
    """本人が縛られているルール一つ。守り具合は強制度と忠実度から引いた言葉(`social_group/membership.py` の `compliance`)。"""

    kind: str
    text: str
    situation: str | None = None
    sanction: str | None = None
    enforcement: str | None = None
    fidelity: str | None = None
    compliance: str
    # 本人がなぜそう受け止めているか
    reason: str | None = None


class KnownGroup(Material):
    """本人が属する群れ。"""

    name: str
    reading: str | None = None
    kind: str
    text: str
    hierarchy: str | None = None
    closedness: str | None = None
    roles: list[str]
    rank: int | None = None
    inner: bool = False
    # じかの所属の行の説明
    member_text: str | None = None
    # この群れのルールのうち、本人が縛られているもの
    norms: list[KnownNorm]
    # 知っている群れの来歴と、自分の所属の来歴
    histories: list[KnownHistory]
    # 知っている群れどうしの線(「相手の群れ: 線の名(向き)。中身」)
    ties: list[str]
    # じかに属する群れの、すぐ下の群れ(「群れの名: 下の群れの成員の役」)。下の群れから入っただけの人物には出さない
    children: list[str] = []


class KnownGroupFace(Material):
    """成員でないが知っている群れの、外から見た姿。"""

    name: str
    # 本当の名で知っているときだけ、その読み(通り名の読みは持たない)
    reading: str | None = None
    public_text: str | None = None
    # 本人から見た間柄と、本人が知っている姿(外からの見方の行)
    relation: str | None = None
    view_text: str | None = None


class KnownIdea(Material):
    kind: str
    # 知っている履歴の行(作中の呼び名と受け止め方)
    names: list[KnownName]


class KnownEvent(Material):
    name: str
    time: Timestamp
    location_name: str | None = None
    # 居合わせた人物の名前(本人も含む)
    characters: list[str]
    # 新しい出来事だけ本文、それより前は要約(要約がまだ無ければ空)
    text: str | None = None
    summary: str | None = None


class EpisodeSummaryText(Material):
    text: str


class EpisodeLocationName(Material):
    name: str | None = None


class KnownEpisode(Material):
    title: str
    start: Timestamp
    end: Timestamp | None = None
    location: EpisodeLocationName | None = None
    # 要約がまだ作られていなければ空(題と時期だけを覚えている)
    summary: EpisodeSummaryText | None = None


class KnownMotivation(Material):
    id: int
    start: Timestamp
    # 終わった時刻。効いている行は空
    end: Timestamp | None = None
    strength: int
    text: str


def _strength(strength: int) -> str:
    return f"{strength}({constants.MOTIVATION_STRENGTHS.get(strength, '')})"


def _motivations_for_prompt(motivations: list[KnownMotivation], sense: TimeSense, now: Stamp,
                            ) -> dict[str, list[dict[str, Any]]]:
    """効いている行は、話の差分で指せるように id を付ける。終わった行は指して変えられないので id を付けない。"""
    return {
        "モチベーション(強い順)": [
            {"モチベーションid": motivation.id, "強さ": _strength(motivation.strength), "内容": motivation.text,
             "いつから": sense.ago(motivation.start, now)}
            for motivation in motivations if motivation.end is None],
        "昔のモチベーション(強い順)": [
            {"強さ": _strength(motivation.strength), "内容": motivation.text, "いつから": sense.ago(motivation.start, now),
             "いつ終わった": sense.ago(motivation.end, now)}
            for motivation in motivations if motivation.end is not None],
    }


def _events_for_prompt(events: list[KnownEvent], sense: TimeSense, now: Stamp) -> list[dict[str, Any]]:
    return [{"いつ": sense.ago(event.time, now), "名前": event.name, "場所": event.location_name,
             "居合わせた人物": event.characters,
             **({"本文": event.text} if event.text is not None else {"要約": event.summary})}
            for event in events]


class KnowledgeSerialized(Material):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    time: Stamp
    me: KnownSelf
    # 本人の、その時刻の名字・口調など
    parameters: CharacterParameterValues
    relations: list[CharacterRelationLine]
    # もう終わった関係のうち、その場にいる相手と、プロット(人物モードなら方向づけ)に名前の出る相手の行
    past_relations: list[dict[str, Any]]
    characters: list[KnownCharacter]
    ideas: list[KnownIdea]
    places: list[KnownPlace]
    # 本人が居合わせた出来事(古い順)。人物モード(`expansion/acting.py`)は出来事を別に渡すので None にして、見出しごと出さない
    events: list[KnownEvent] | None = None
    # 本人が登場人物だった前の話(古い順)。出来事と同じく、人物モードは None にして見出しごと出さない
    episodes: list[KnownEpisode] | None = None
    # 本人のモチベーション(強い順。終わった行は `end` を持つ)。人物モードは別に渡すので None にして、見出しごと出さない
    motivations: list[KnownMotivation] | None = None
    # 本人が属する群れ(じかの所属・住人 → みなしの上の群れ)と、属していない群れの縛られているルール(しがらみ)、知っている群れ
    groups: list[KnownGroup] = []
    bound_outside: list[KnownNorm] = []
    known_groups: list[KnownGroupFace] = []
    # 今の時刻(「いま」)を出すか。人物モードは自分の材料の頭に出すので外す
    with_now: bool = True
    # その場にいる人物。渡すと、ほかの相手との関係の行は来歴を落とす(話の人物役。関係の行の来歴が材料の大半を占めた)
    present_ids: frozenset[int] | None = None
    # 頭に出す材料の読み方(人物役・対話役の読む `ReadKnowledge`)
    notes: str | None = None
    # 隔たりを数える暦(組み立てたときの文脈の暦。dump するときの文脈に左右されない)
    calendar: Calendar | None = Field(default_factory=active_calendar)

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        me, parameters, now, sense = self.me, self.parameters, self.time, TimeSense(self.calendar)
        events = {} if self.events is None else {
            "居合わせた出来事(古い順)": _events_for_prompt(self.events, sense, now)}
        episodes = {} if self.episodes is None else {
            "居合わせた話(古い順)": [
                {"いつ": _span(sense, now, episode.start, episode.end), "題": episode.title,
                 "場所": episode.location.name if episode.location is not None else None,
                 "要約": episode.summary.text if episode.summary is not None else None}
                for episode in self.episodes]}
        motivations = {} if self.motivations is None else _motivations_for_prompt(self.motivations, sense, now)
        return {
            **({"材料の読み方": self.notes} if self.notes else {}),
            **({"いま": sense.now_for_prompt(now)} if self.with_now else {}),
            "自分": {
                "名前": me.name, **reading_for_prompt(me.reading), "年齢": me.age, **me.looks.model_dump(), "名字": parameters.family_name,
                "一人称": parameters.first_person, "二人称": parameters.second_person, "三人称": parameters.third_person,
                "口調": parameters.tone, "方言": parameters.dialect, "人物像": me.text, "ミーム": me.meme,
                "行動原理": me.principle, "性格": personality_for_prompt(parameters),
                "癖(場面ごとの振る舞い)": [
                    {"癖id": nuance.id, **({"相手": nuance.target.name} if nuance.target is not None else {}),
                     "場面": nuance.situation, "振る舞い": nuance.text}
                    for nuance in me.nuances if nuance.kind == NuanceKind.HABIT],
                "思い込み": [nuance.text for nuance in me.nuances if nuance.kind == NuanceKind.BELIEF],
                "来歴(古い順)": _histories_for_prompt(me.histories, sense, now),
                **({"省いた来歴": f"ほかに古い来歴が {me.omitted_histories} 件ある。上に無い昔のことを、無かったことにはしない"}
                   if me.omitted_histories else {}),
                "スキル": _skills_for_prompt(me.skills, sense, now),
                **episodes,
                **events,
                **motivations,
            },
            "関係": _relations_for_prompt(self.relations, sense, now, me.id, self.present_ids),
            "昔の関係": self.past_relations,
            "属する群れ": [_group_for_prompt(group, sense, now) for group in self.groups],
            "属していない群れのルールで、縛られているもの": [_norm_for_prompt(norm) for norm in self.bound_outside],
            "知っている群れ(外から)": [{"名前": face.name, **reading_for_prompt(face.reading),
                                    "姿": face.public_text, "間柄": face.relation,
                                    "知っていること": face.view_text} for face in self.known_groups],
            "知っている人物": [_character_for_prompt(character, sense, now) for character in self.characters],
            "知っているアイデア": [_idea_for_prompt(idea) for idea in self.ideas],
            "知っている場所": [{"名前": place.name, **reading_for_prompt(place.reading),
                          "来歴(古い順)": _histories_for_prompt(place.histories, sense, now)}
                         for place in self.places],
        }


def _norm_for_prompt(norm: KnownNorm) -> dict[str, Any]:
    return {"種別": norm.kind, "決まり": norm.text, "場面": norm.situation, "破ったときの扱い": norm.sanction,
            "強制度": norm.enforcement or "並", "忠実度": norm.fidelity or "並", "守り具合": norm.compliance,
            "受け止め方": norm.reason}


def _group_for_prompt(group: KnownGroup, sense: TimeSense, now: Stamp) -> dict[str, Any]:
    return {"名前": group.name, **reading_for_prompt(group.reading), "種別": group.kind, "芯": group.text, "序列の厳しさ": group.hierarchy or "並",
            "よそ者への閉じ方": group.closedness or "並", "自分の役": group.roles, "序列(1 が頭)": group.rank,
            "内輪": group.inner, "自分の立場": group.member_text,
            "縛られているルール": [_norm_for_prompt(norm) for norm in group.norms],
            "来歴(古い順)": _histories_for_prompt(group.histories, sense, now), "ほかの群れとの線": group.ties,
            "下の群れ": group.children}


def _character_for_prompt(character: KnownCharacter, sense: TimeSense, now: Stamp) -> dict[str, Any]:
    return {"名前": character.name, **reading_for_prompt(character.reading), **character.looks.model_dump(), "人物像": character.text, "所属": character.groups,
            "来歴(古い順)": _histories_for_prompt(character.histories, sense, now),
            "スキル": _skills_for_prompt(character.skills, sense, now),
            **({"昔の関係": character.past_relations} if character.past_relations else {})}


class KnownCharactersSerialized(Material):
    """知っている人物の外見・芯・来歴(本人が知る行だけ)と、もう終わった関係。人物モードは、目の前に初めて来たときにだけ渡す。"""

    time: Stamp
    characters: list[KnownCharacter]
    calendar: Calendar | None = Field(default_factory=active_calendar)

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        sense = TimeSense(self.calendar)
        return {"人物": [_character_for_prompt(character, sense, self.time) for character in self.characters]}


def _idea_for_prompt(idea: KnownIdea) -> dict[str, Any]:
    return {"種別": idea.kind,
            "知っている呼び名": [{"呼び名": name.name, **reading_for_prompt(name.reading), "受け止め方": name.detail} for name in idea.names]}


class KnownIdeasOfWord(Material):
    word: str
    ideas: list[KnownIdea]
    past_relations: list[dict[str, Any]]


class KnownIdeasSerialized(Material):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    words: list[KnownIdeasOfWord]

    @model_serializer
    def _for_prompt(self) -> list[dict[str, Any]]:
        return [{"語": word.word, "知っているアイデア": [_idea_for_prompt(idea) for idea in word.ideas],
                 "昔の関係": word.past_relations}
                for word in self.words]


def _related_ids(s: Session, character: Character, time: Stamp, with_past: bool = False) -> list[int]:
    """本人が知っている関係の行(`common_query.relation_known_by`)の相手。`with_past` なら、もう終わった関係の相手も入れる。
    呼び名(`called`)でしか知らない相手は入れない(外見・芯・来歴を渡さず、関係の行の呼び名と説明だけで知る)。"""
    relations = s.scalars(select(CharacterRelation).where(
        or_(CharacterRelation.character_1_id == character.id, CharacterRelation.character_2_id == character.id),
        or_(dated_alive_at(CharacterRelation, time), dated_ended_at(CharacterRelation, time) if with_past else false()),
        common_query.relation_known_by(character.id, time))
        .order_by(CharacterRelation.id)).all()
    past = [relation for relation in relations if relation.end is not None and relation.end <= time]
    current = [relation for relation in relations if relation not in past]
    aliased = _aliases_with_past(current, past, character.id)
    ids = [relation.character_2_id if relation.character_1_id == character.id else relation.character_1_id
           for relation in relations]
    return [id_ for id_ in dict.fromkeys(ids) if id_ != character.id and id_ not in aliased]


def _skills(s: Session, character: Character, viewer: Viewer, owned: Sequence[CharacterSkill]) -> list[KnownSkill]:
    """来歴の行を一つも知らないスキルは、持っていることも知らないので入れない。"""
    known = [KnownSkill(name=skill.name, histories=known_histories(skill.histories, viewer))
             for skill in skills.techniques_of(s, character.id, owned)]
    return [skill for skill in known if skill.histories]


def _ideas(s: Session, viewer: Viewer, mentioned: Callable[[list[str]], bool]) -> list[KnownIdea]:
    """知っているアイデアのうち、本質の名前か知っている呼び名で `mentioned` に当たるもの。"""
    return [known.idea for known in _known_ideas(s, viewer) if mentioned([known.essence, *known.called])]


@dataclass(frozen=True)
class _Known:
    idea: KnownIdea
    # 本質の名前(人物は知らない)と、知っている呼び名
    essence: str
    called: list[str]


def _known_ideas(s: Session, viewer: Viewer) -> list[_Known]:
    told = select(IdeaHistoryKnower.idea_history_id).where(IdeaHistoryKnower.knower_id == viewer.character_id)
    rows = s.scalars(
        select(IdeaHistory)
        .where(IdeaHistory.id.in_(told), dated_alive_at(IdeaHistory, viewer.time))
        .options(joinedload(IdeaHistory.idea))
        .order_by(IdeaHistory.idea_id, IdeaHistory.id)
        .execution_options(populate_existing=True)).all()
    known: dict[int, _Known] = {}
    for row in rows:
        if not knows(row.knowers, viewer):
            continue
        entry = known.setdefault(row.idea_id, _Known(KnownIdea(kind=row.idea.kind, names=[]), row.idea.name, []))
        entry.idea.names.append(KnownName(name=row.name, detail=row.detail,
                                          reading=row.idea.reading if row.name == row.idea.name else None))
        entry.called.append(row.name)
    return list(known.values())


def _places(s: Session, viewer: Viewer) -> list[KnownPlace]:
    """知っている場所の来歴を、場所ごとに。知る相手に当たる行が一つも無い場所は入れない。"""
    told = select(LocationHistoryKnower.location_history_id).where(LocationHistoryKnower.knower_id == viewer.character_id)
    rows = s.scalars(
        select(LocationHistory)
        .where(LocationHistory.id.in_(told))
        .options(joinedload(LocationHistory.location))
        .order_by(LocationHistory.location_id, LocationHistory.id)
        .execution_options(populate_existing=True)).all()
    by_location: dict[int, list[LocationHistory]] = {}
    for row in rows:
        by_location.setdefault(row.location_id, []).append(row)
    places = [KnownPlace(name=histories[0].location.name, reading=histories[0].location.reading,
                         histories=known_histories(histories, viewer))
              for histories in by_location.values()]
    return [place for place in places if place.histories]


def _in_text(text: str) -> Callable[[list[str]], bool]:
    text = normalized(text)

    def mentioned(name: str) -> bool:
        name = normalized(name)
        return bool(name) and name in text
    return lambda names: any(mentioned(name) for name in names)


# 一字の名前は、ほかの語の一部に当たりすぎる
_MIN_NAME_LETTERS = 2


def _about(names: Iterable[str | None]) -> Callable[[str], bool]:
    """文に `names` のどれかが出るか。来歴は姓や名だけで呼ぶので、中黒で分けた所ごとに見る。"""
    words = {part for name in names if name for part in re.split(r"[・\s]", name) if len(part) >= _MIN_NAME_LETTERS}
    return lambda text: any(word in text for word in words)


def _same_word(word: str) -> Callable[[list[str]], bool]:
    word = normalized(word)
    return lambda names: bool(word) and any(normalized(name) == word for name in names)


def _of_word(word: str) -> Callable[[list[str]], bool]:
    """語が名前の一部か、名前が語の一部なら当たる(「泥鰻の巣」で「泥鰻」、「鰻」で「泥鰻」)。"""
    word = normalized(word)

    def overlaps(name: str) -> bool:
        name = normalized(name)
        return bool(word and name) and (word in name or (len(name) >= _MIN_NAME_LETTERS and name in word))
    return lambda names: any(overlaps(name) for name in names)


def _events(s: Session, character_id: int, time: Stamp) -> list[KnownEvent]:
    """`time` までに本人が居合わせた出来事。古い順。"""
    rows = s.scalars(
        common_query.events_of_character_select(character_id, until=time, limit=constants.KNOWLEDGE_EVENT_LIMIT)
        .options(selectinload(Event.summary))
        .execution_options(populate_existing=True)).all()
    return [KnownEvent(name=row.name, time=row.time, location_name=None if row.location is None else row.location.name,
                       characters=[link.character.name for link in row.event_characters if link.character is not None],
                       text=row.text if index < constants.KNOWLEDGE_EVENT_TEXT_COUNT else None,
                       summary=None if row.summary is None else row.summary.text)
            for index, row in reversed(list(enumerate(rows)))]


def _episodes(s: Session, character_id: int, time: Stamp, acting_episode_id: int | None) -> list[KnownEpisode]:
    rows = s.scalars(past_episodes_select(character_id, time, acting_episode_id)
                     .options(selectinload(Episode.summary), selectinload(Episode.plot).joinedload(Plot.location))
                     .execution_options(populate_existing=True)).all()
    return [KnownEpisode.model_validate(row) for row in reversed(rows)]


def _motivations(s: Session, character_id: int, time: Stamp) -> list[KnownMotivation]:
    """`time` までに生まれた本人の行。強い順に、効いている行と終わった行を合わせて決まった件数まで。
    終わった行は、同じ中身の効いている行(強さが変わっただけ)か、もっと強い同じ中身の終わった行があれば外す。"""
    rows = s.scalars(
        select(CharacterMotivation)
        .where(CharacterMotivation.character_id == character_id, CharacterMotivation.start <= time)
        .order_by(CharacterMotivation.strength.desc(), CharacterMotivation.start.desc(), CharacterMotivation.id.desc())
    ).all()
    ended = {row.id for row in rows if row.end is not None and row.end <= time}
    seen = {row.text for row in rows if row.id not in ended}
    picked: list[KnownMotivation] = []
    for row in rows:
        if row.id in ended:
            if row.text in seen:
                continue
            seen.add(row.text)
        picked.append(KnownMotivation(id=row.id, start=row.start, end=row.end if row.id in ended else None,
                                      strength=row.strength, text=row.text))
        if len(picked) >= constants.KNOWLEDGE_MOTIVATION_LIMIT:
            break
    return picked


def _norm_line(norm: SocialGroupNorm, row: SocialGroupNormCharacter) -> KnownNorm:
    return KnownNorm(kind=norm.kind, text=norm.text, situation=norm.situation, sanction=norm.sanction,
                     enforcement=norm.enforcement, fidelity=row.fidelity,
                     compliance=membership.compliance(norm.enforcement, row.fidelity), reason=row.text)


def _groups(s: Session, character: Character, time: Stamp) -> tuple[list[KnownGroup], list[KnownNorm], list[KnownGroupFace]]:
    """本人が属する群れ・属していない群れで縛られているルール・外から知っている群れ(`social_group/membership.py`)。"""
    memberships = membership.memberships_of(s, character.id, time)
    bindings = membership.bindings_of(s, character.id, time)
    member_ids = {row.group_id for row in memberships}
    face_ids = membership.known_group_ids(s, character.id, time, member_ids)
    group_ids = member_ids | set(face_ids) | {binding.group_id for binding in bindings}
    groups = {group.id: group for group in s.scalars(select(SocialGroup).where(SocialGroup.id.in_(group_ids))).all()}
    norms = {norm.id: norm for norm in s.scalars(select(SocialGroupNorm).where(
        SocialGroupNorm.id.in_([binding.norm_id for binding in bindings]))).all()}
    rows = {row.id: row for row in s.scalars(select(SocialGroupNormCharacter).where(
        SocialGroupNormCharacter.id.in_([binding.binding_id for binding in bindings]))).all()}
    members = {row.id: row for row in s.scalars(select(SocialGroupMember).where(
        SocialGroupMember.id.in_([row.member_id for row in memberships if row.member_id is not None]))).all()}
    viewer = Viewer(character_id=character.id, time=time)

    def tie_line(tie: SocialGroupTie, own_id: int) -> str:
        other = groups.get(tie.social_group_2_id if tie.social_group_1_id == own_id else tie.social_group_1_id) \
            or s.get_one(SocialGroup, tie.social_group_2_id if tie.social_group_1_id == own_id else tie.social_group_1_id)
        name = other.name if other.id in member_ids else (other.public_name or other.name)
        return f"{name}: {tie.relation}({tie.stance})" + (f"。{tie.text}" if tie.text else "")

    def child_lines(group_id: int) -> list[str]:
        roles = {edge.social_group_id: edge.member_role for edge in s.scalars(select(SocialGroupParent).where(
            SocialGroupParent.parent_social_group_id == group_id, alive_at(SocialGroupParent, time))).all()}
        return [s.get_one(SocialGroup, child_id).name + (f": {roles[child_id]}" if roles.get(child_id) else "")
                for child_id in membership.child_group_ids(s, group_id, time)]

    known = []
    for row in memberships:
        group = groups[row.group_id]
        member = members.get(row.member_id) if row.member_id is not None else None
        histories = [KnownHistory(start=history.start, description=history.description)
                     for history in group.histories if history.covers(time) and knows(history.knowers, viewer)]
        if member is not None:
            histories += [KnownHistory(start=history.start, kind=history.kind, description=history.description)
                          for history in member.histories if history.covers(time) and knows(history.knowers, viewer)]
        known.append(KnownGroup(
            name=group.name, reading=group.reading, kind=group.kind, text=group.text, hierarchy=group.hierarchy, closedness=group.closedness,
            roles=list(dict.fromkeys(role.role for role in row.roles)), rank=row.rank, inner=row.inner,
            member_text=member.text if member is not None else None,
            norms=[_norm_line(norms[binding.norm_id], rows[binding.binding_id])
                   for binding in bindings if binding.group_id == group.id],
            histories=sorted(histories, key=by_start),
            ties=[tie_line(tie, group.id) for tie in membership.known_ties(s, character.id, [group.id], time)],
            children=child_lines(group.id) if member is not None else []))
    outside = [_norm_line(norms[binding.norm_id], rows[binding.binding_id])
               for binding in bindings if binding.group_id not in member_ids]
    views = {view.social_group_id: view for view in s.scalars(select(SocialGroupView).where(
        SocialGroupView.character_id == character.id, dated_alive_at(SocialGroupView, time))).all()}
    called = {group_id: (views[group_id].called if group_id in views else None)
              or groups[group_id].public_name or groups[group_id].name for group_id in face_ids}
    faces = [KnownGroupFace(
        name=called[group_id],
        reading=groups[group_id].reading if called[group_id] == groups[group_id].name else None,
        public_text=groups[group_id].public_text, relation=views[group_id].relation if group_id in views else None,
        view_text=views[group_id].text if group_id in views else None) for group_id in face_ids]
    return known, outside, faces


def knowledge_of(
    s: Session, character_id: int, time: Stamp, plot_text: str, scene_ids: set[int] | None,
    acting_episode_id: int | None, with_events: bool = False, with_motivations: bool = False, with_now: bool = True,
    trim_relations: bool = False, notes: str | None = None,
) -> KnowledgeSerialized:
    """アイデアは、`plot_text` に名前の出るものだけを入れる。
    知っている人物(外見・芯・来歴)は、関係のある人物のうち `scene_ids`(話の登場人物・名前だけ出る人物)にいる人物だけ。
    ほかの関係のある人物は「関係」の名前と間柄だけで足りる。`scene_ids` が None なら(話を渡さないとき)関係のある人物すべて。
    居合わせた出来事は `with_events`、本人のモチベーションは `with_motivations`、今の時刻は `with_now` のときだけ入れる
    (人物モードは出来事・モチベーション・今の時刻を別に渡す)。`trim_relations` なら、`scene_ids` にいない相手との関係の行は来歴を落とす。
    もう終わった関係は、相手が `scene_ids` にいる行と、`plot_text` に相手の名前の出る行だけを入れ、知っている人物にも、
    `scene_ids` にいる昔の相手を入れる。"""
    character = common_query.get_row(s, Character, character_id)
    viewer = Viewer(character_id=character.id, time=time)
    # 話を渡さないときは絞る相手がいないので、昔の相手は名前で引かせる
    related_ids = _related_ids(s, character, time, with_past=scene_ids is not None)
    other_ids = [id_ for id_ in related_ids if scene_ids is None or id_ in scene_ids]
    relations, in_plot = relations_at(s, [character], time, dated_alive_at, character.id), _in_text(plot_text)
    groups, bound_outside, known_groups = _groups(s, character, time)
    ideas = _ideas(s, viewer, in_plot)
    partners = [_partner(relation, character.id) for relation in relations]
    histories, omitted = _trimmed_histories(known_histories(character.histories, viewer), _about(
        [*(partner.name for partner in partners if partner.id in (scene_ids or ())), *(name.name for idea in ideas for name in idea.names)]))
    owned = skills.skills_by_character(s, [character.id, *other_ids])
    return KnowledgeSerialized(
        time=time,
        me=KnownSelf(id=character.id, name=character.name, reading=character.reading, age=age_at(character, time),
                     looks=appearance_of(s, character, time, owned[character.id]),
                     text=character.text, meme=character.meme, principle=character.principle,
                     histories=histories, omitted_histories=omitted,
                     skills=_skills(s, character, viewer, owned[character.id]),
                     nuances=nuances_at(s, character_id, time)),
        parameters=parameters_at(character, time),
        relations=relations,
        past_relations=[past.line for past in _past_relations(s, character, time, relations)
                        if past.partner_id in (scene_ids or ()) or in_plot([past.name or "", past.called or ""])],
        characters=_known_characters(s, viewer, other_ids, time, owned),
        ideas=ideas,
        places=_places(s, viewer),
        events=_events(s, character_id, time) if with_events else None,
        episodes=_episodes(s, character_id, time, acting_episode_id) if with_events else None,
        motivations=_motivations(s, character_id, time) if with_motivations else None,
        groups=groups, bound_outside=bound_outside, known_groups=known_groups,
        with_now=with_now,
        present_ids=frozenset(scene_ids) if trim_relations and scene_ids is not None else None,
        notes=notes,
    )


def _known_characters(s: Session, viewer: Viewer, other_ids: list[int], time: Stamp,
                      owned: dict[int, list[CharacterSkill]] | None = None) -> list[KnownCharacter]:
    # 一人ずつ引くと、人物の数だけ db を往復する
    by_id = {other.id: other for other in s.scalars(
        select(Character).where(Character.id.in_(other_ids)).options(selectinload(Character.histories))).all()}
    if owned is None:
        owned = skills.skills_by_character(s, other_ids)
    return [KnownCharacter(id=other.id, name=other.name, reading=other.reading,
                           looks=appearance_of(s, other, time, owned[other.id]), text=other.text,
                           histories=known_histories(other.histories, viewer),
                           skills=_skills(s, other, viewer, owned[other.id]),
                           groups=_visible_groups(s, viewer, other.id))
            for other in (by_id[id_] for id_ in other_ids if id_ in by_id)]


def _visible_groups(s: Session, viewer: Viewer, other_id: int) -> list[str]:
    roles = membership.visible_roles(s, viewer.character_id, other_id, viewer.time)
    names = dict(s.execute(select(SocialGroup.id, SocialGroup.name).where(
        SocialGroup.id.in_([group_id for group_id, _ in roles]))).all())
    return list(dict.fromkeys(f"{names[group_id]}: {role}" for group_id, role in roles if group_id in names))


def known_characters_of(s: Session, character_id: int, other_ids: list[int], time: Stamp) -> KnownCharactersSerialized:
    """`character_id` の人物が知っている、`other_ids` の人物の外見・芯・来歴(知る行だけ)と、もう終わった関係。"""
    character = common_query.get_row(s, Character, character_id)
    past = _past_relations(s, character, time, relations_at(s, [character], time, dated_alive_at, character.id))
    characters = _known_characters(s, Viewer(character_id=character.id, time=time), other_ids, time)
    for other in characters:
        other.past_relations = [entry.line for entry in past if entry.partner_id == other.id]
    return KnownCharactersSerialized(time=time, characters=characters)


def known_ideas_by_words(s: Session, character_id: int, time: Stamp, words: list[str]) -> KnownIdeasSerialized:
    """語ごとに、人物が知っているアイデアのうち、知っている呼び名が語と同じもの。無ければ、呼び名と語の重なるもの(`_of_word`)。
    知らなければ空。本質の名前では当てない(「影堂」で、本質の名前が「影堂の頭」の「波止場裏のおばあさん」が返り、
    人物の知らない二つが結びつく)。もう終わった関係も、相手の知っている名前で同じように引く。"""
    character = common_query.get_row(s, Character, character_id)
    known = _known_ideas(s, Viewer(character_id=character.id, time=time))
    past = _past_relations(s, character, time, relations_at(s, [character], time, dated_alive_at, character.id))

    def of(word: str) -> KnownIdeasOfWord:
        same, overlaps = _same_word(word), _of_word(word)
        return KnownIdeasOfWord(
            word=word,
            ideas=[entry.idea for entry in known if same(entry.called)]
            or [entry.idea for entry in known if overlaps(entry.called)],
            past_relations=[entry.line for entry in past if same([entry.called or ""])]
            or [entry.line for entry in past if overlaps([entry.called or ""])])
    return KnownIdeasSerialized(words=[of(word) for word in dict.fromkeys(words)])
