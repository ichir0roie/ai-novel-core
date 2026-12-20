#!/usr/bin/env python3
"""話のあとに、登場人物ごとの差分(この話で起きたこと・知ったこと、知り合った相手、身に着けた・外した物、移った住まい)と、
登場人物が言ったセリフを、AI を挟まずに db へ入れる(`data_access_logic/readme.md` の「話の差分」)。
手番を回した話では、人物役が書いたモチベーションの増減も、人物モードと同じ形(`character/motivations.py` の `apply_changes`)で入れる。
本文から AI が書く差分は、AI がモチベーションを読まないので増減を持たない。

差分は、手番を回した話では人物役が自分の演じた手番から書き(`tool.episode_session close`)、手番を回していない話では
AI が本文から一度に書く(`outcomes_draft`、流れ `flows/episode.py` の `reflect_episode`)。どちらも同じ形で `apply_outcomes` に渡す。
当てられない値(装いに無い物・候補に無い場所・登場人物でない相手)は入れずに `skipped` に返し、損失として許す。
"""
from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_serializer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from data_access_logic.ai_client import AIClient
from data_access_logic.character.commit_character_relation import CommitCharacterRelation
from data_access_logic.character.commit_character_skill import CommitCharacterSkill
from data_access_logic.character.motivations import apply_changes
from data_access_logic.character.form import CharacterRelationCreateForm, CharacterSkillCreateForm
from data_access_logic.character.models import NuanceLine
from data_access_logic.character.moves import move_destinations, update_locations
from data_access_logic.character.nuances import apply_nuance_changes, nuances_at
from data_access_logic.character.record import (
    CharacterHistoryRow, CharacterMove, CharacterRelationHistoryRow, CharacterSkillHistoryRow, MotivationChange,
)
from data_access_logic.episode.material import load_episode
from data_access_logic.episode.mentions import cast_characters
from data_access_logic.event.progress_models import NUANCE_CHANGES_NOTE, NuanceChangeDraft
from data_access_logic.idea.models import normalized
from data_access_logic.material import Material
from data_access_logic.query import common_query
from data_access_logic.query.period import alive_at, dated_alive_at
from data_access_logic.social_group import membership
from data_access_logic.social_group.commit_social_group_view import CommitSocialGroupView
from data_access_logic.social_group.form import SocialGroupViewCreateForm
from db.child_lists import appended_history
from db.schema import (
    Character, CharacterHistory, CharacterMotivation, CharacterRelationHistory, CharacterSkill, CharacterSkillHistory,
    Episode, Idea, IdeaHistory, IdeaHistoryKnower, Location, SocialGroup, SocialGroupView, StyleScope,
)
from db.stamp import Stamp

logger = logging.getLogger(__name__)

WORN_KIND = "装い"


def outcome_time(start: Stamp) -> Stamp:
    """話の差分を書く時刻。話の時刻ちょうどに書くと、その話を演じ直す人物役(話の時刻までの行を読む)に、
    演じ終えた結果が前もって知っていたこととして混ざるので、話の時刻の直後にする。"""
    return start.plus_seconds(1)

_SYSTEM = f"""\
話の本文と登場人物を渡すので、登場人物ごとに、この話の前と後で変わったこと(差分)を返す。
- 来歴(histories)は、この話でその人物の何が変わったかだけを、一つの変わり目につき一行で書く。境遇・立場・身の上が変わったこと、
  初めて知った事実・秘密、忘れられない出来事(誰かを失った・救われた・裏切られた・約束を交わした)。話の中でしたことの流れ
  (どこへ行った・何を食べた・誰と話した)は書かない(話の要約に残る)。変わったことの無い人物は挙げない。本人だけが知る行になるので、
  ほかの人物の秘密を知ったなら、知った人物の行に「誰の何を知ったか」を書く(秘密を持つ人物の行には書かない)。
- 知り合った相手(met)は、この話で初めて言葉を交わした・名乗り合った相手だけ。すでにある関係の相手は挙げない。
- すでに関係のある相手(ties)は、この話で二人のあいだに起き、次に会ったときの態度が変わることだけを、相手一人につき一行で書く
  (繰り返されるやり取りとその受け止め・約束・貸し借り・喧嘩・仲直り・呼び名)。話の流れは書かない。変わらなければ挙げない。
  関係の来歴は相手も読むので、相手から見て分かること(言い返した・黙った・笑って流した)だけを書き、口に出さない胸の内は来歴に書く。
- 身に着けた・手にした物(worn)と、外した・手放した・壊れた物(removed)は、人から見て分かる物だけ。removed は「今の装い」にある名前から選ぶ。
- 住まい・拠点を移したときだけ moved_to に移動先の候補の名前を書く。
- この話で初めて見聞きして知った物事・制度・言葉・組織(群れ)の名前(learned)は、本文で出てきた呼び名のまま書く。人の名前と地名は入れない。
- 人物は登場人物の人物idからだけ選ぶ。変わったことの無い人物は挙げない。

{NUANCE_CHANGES_NOTE}"""


class MetCharacter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: int = Field(description="この話で初めて知り合った相手の人物id")
    relation: str = Field(min_length=1, description="本人から見た相手の、短い関係の名前")
    history: str = Field(min_length=1, description="この話で二人のあいだに起きたこと")


class RelationTie(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: int = Field(description="すでに関係のある相手の人物id")
    history: str = Field(
        min_length=1, description="この話で二人のあいだに起き、次に会ったときの態度が変わること。相手から見て分かることだけ")


class WornItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, description="身に着けた・手にした物の名前")
    description: str = Field(min_length=1, description="どうしたか(手にした・羽織った・受け取ったなど)と、物の今の姿")


class CharacterOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: int = Field(description="人物id")
    histories: list[str] = Field(default=[], description="この話で本人の何が変わったかの来歴の行。一つの変わり目につき一行")
    met: list[MetCharacter] = Field(default=[], description="この話で初めて知り合った相手")
    ties: list[RelationTie] = Field(
        default=[], description="すでに関係のある相手とのあいだで、この話で起き、次に会ったときの態度が変わること。相手一人につき一行")
    worn: list[WornItem] = Field(default=[], description="この話で身に着けた・手にした、人から見て分かる物")
    removed: list[str] = Field(default=[], description="この話で外した・手放した・壊れた物の名前(今の装いの名前)")
    moved_to: str | None = Field(default=None, description="住まい・拠点を移した先の場所の名前。移していなければ空")
    learned: list[str] = Field(
        default=[], description="この話で初めて知った物事・制度・言葉の名前(作中の呼び名)。人の名前と地名は入れない")
    nuance_changes: list[NuanceChangeDraft] = Field(
        default=[], description="この話で新しく見えた・変わった、この人物の癖と思い込み。character_id はこの人物")


class OutcomesDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcomes: list[CharacterOutcome] = Field(description="登場人物ごとの差分。変わったことのある人物だけ")


class OutcomesForm(BaseModel):
    episode_id: int
    outcomes: list[CharacterOutcome]
    # 人物役が書いた、本人のモチベーションの増減
    motivations: list[MotivationChange] = []


class AppliedOutcomes(Material):
    histories: int = 0
    # 「誰から→誰へ: 関係」
    relations: list[str] = []
    # 「誰から→誰へ: 来歴」。すでにある関係に足した来歴の行
    ties: list[str] = []
    # 「人物: 物」
    worn: list[str] = []
    removed: list[str] = []
    # 「人物 → 場所」
    moves: list[str] = []
    # 「人物: 呼び名」。知る相手に入れたアイデアの呼び名
    learned: list[str] = []
    # 「人物: 内容(強さ n)」。足した行
    motivations: list[str] = []
    # 「人物: 内容」。終えた行(強さが変わった行も含む)
    ended_motivations: list[str] = []
    # 「人物: 場面 → 振る舞い」。足した癖・思い込み
    nuances: list[str] = []
    # 当てられずに入れなかったもの
    skipped: list[str] = []


def _worn_skills(s: Session, character_id: int) -> list[CharacterSkill]:
    return [skill for skill in s.scalars(common_query.character_skills_select(character_id)).all()
            if skill.kind == WORN_KIND]


def _active_history(skill: CharacterSkill, time: Stamp) -> CharacterSkillHistory | None:
    return next((history for history in skill.histories if history.covers(time)), None)


def _wear(s: Session, character: Character, item: WornItem, time: Stamp, applied: AppliedOutcomes) -> None:
    """同じ名前の装いがあれば、外していればその来歴に着けた行を足し、着けたままなら何もしない。無ければ装いを足す。"""
    skill = next((skill for skill in _worn_skills(s, character.id) if skill.name == item.name), None)
    row = CharacterSkillHistoryRow(start=time, description=item.description)
    if skill is None:
        CommitCharacterSkill(CharacterSkillCreateForm(
            character_id=character.id, name=item.name, kind=WORN_KIND, text=item.description, histories=[row])).execute(s)
    elif _active_history(skill, time) is None:
        history = appended_history(row, CharacterSkillHistory, owner=character)
        history.character_skill_id = skill.id
        s.add(history)
    else:
        return
    applied.worn.append(f"{character.name}: {item.name}")


def _remove(s: Session, character: Character, name: str, time: Stamp, applied: AppliedOutcomes) -> None:
    skill = next((skill for skill in _worn_skills(s, character.id) if skill.name == name), None)
    history = None if skill is None else _active_history(skill, time)
    if history is None:
        applied.skipped.append(f"{character.name}の外した物「{name}」は、今の装いに無い")
        return
    history.end = time
    applied.removed.append(f"{character.name}: {name}")


def _destination(s: Session, location_id: int | None, time: Stamp, name: str) -> int | None:
    """話の場所から届く移動先の候補のうち、名前の同じ場所。候補に無ければ、名前の同じ場所が一つだけのときその場所。"""
    if location_id is not None:
        for destination in move_destinations(s, location_id, time):
            if destination.name == name:
                return destination.id
    found = s.scalars(select(Location.id).where(Location.name == name)).all()
    return found[0] if len(found) == 1 else None


def _learn(s: Session, character: Character, name: str, episode: Episode, time: Stamp, applied: AppliedOutcomes) -> None:
    """話の時刻・場所で効くアイデアの呼び名のうち、呼び名か本質の名前が `name` と同じ行の知る相手に入れる。"""
    location = episode.plot.location
    scope_ids = [] if location is None else common_query.idea_scope_ids(s, location.id)
    story_ids = [] if episode.plot.story_id is None else common_query.story_path_ids(s, episode.plot.story_id)
    wanted = normalized(name)
    rows = [row for row in s.scalars(
        select(IdeaHistory).join(Idea, Idea.id == IdeaHistory.idea_id)
        .where(dated_alive_at(IdeaHistory, time),
               or_(IdeaHistory.location_id.is_(None), IdeaHistory.location_id.in_(scope_ids)),
               or_(Idea.story_id.is_(None), Idea.story_id.in_(story_ids)))
        .options(joinedload(IdeaHistory.idea))
        .execution_options(populate_existing=True)).all()
        if wanted and wanted in (normalized(row.name), normalized(row.idea.name))]
    if not rows:
        if not _learn_group(s, character, name, story_ids, time, applied):
            applied.skipped.append(f"{character.name}が知った「{name}」に当たるアイデアの呼び名・群れが無い")
        return
    for row in rows:
        if all(knower.knower_id != character.id for knower in row.knowers):
            s.add(IdeaHistoryKnower(idea_history_id=row.id, knower_id=character.id, start=time))
            applied.learned.append(f"{character.name}: {row.name}")


def _learn_group(s: Session, character: Character, name: str, story_ids: list[int], time: Stamp,
                 applied: AppliedOutcomes) -> bool:
    """アイデアに当たらない語が、作品の道筋にあって話の時刻に続いている群れの名前か表の名に一つだけ当たれば、その人物が
    外から知った群れとして見方の行(`social_group_view`)を足す。人物役は群れを所属と見方の行でしか知らないので、来歴の
    文に書いただけでは次の話で知らない群れになる。もう属している・同じ名で知る見方の行が続いているなら足さない。"""
    wanted = normalized(name)
    groups = [group for group in s.scalars(select(SocialGroup).where(
        or_(SocialGroup.story_id.is_(None), SocialGroup.story_id.in_(story_ids)), alive_at(SocialGroup, time))).all()
        if wanted and wanted in (normalized(group.name), normalized(group.public_name or ""))]
    if len(groups) != 1:
        return False
    group = groups[0]
    if group.id in {row.group_id for row in membership.memberships_of(s, character.id, time)}:
        return True
    # 呼び名が空なら表の名(無ければ名前)で知ることになるので、空にするのはそれと同じ名で知ったときだけ
    called = None if wanted == normalized(group.public_name or group.name) else name
    viewing = s.scalar(select(SocialGroupView).where(
        SocialGroupView.character_id == character.id, SocialGroupView.social_group_id == group.id,
        alive_at(SocialGroupView, time)))
    if viewing is not None and normalized(viewing.called or group.public_name or group.name) == wanted:
        return True
    # 別の呼び名で知っていた群れは、見方を保ったまま呼び名だけを話の時刻で替える(前の話を演じ直す人物役には前の呼び名が渡る)
    if viewing is not None:
        viewing.end = time
    CommitSocialGroupView(SocialGroupViewCreateForm(
        character_id=character.id, social_group_id=group.id, start=time, called=called,
        relation="話で知った" if viewing is None else viewing.relation,
        text=None if viewing is None else viewing.text)).execute(s)
    applied.learned.append(f"{character.name}: {name}(群れ)")
    return True


def _relate(s: Session, character: Character, met: MetCharacter, cast: dict[int, Character], time: Stamp,
            applied: AppliedOutcomes) -> None:
    partner = cast.get(met.character_id)
    if partner is None or partner.id == character.id:
        applied.skipped.append(f"{character.name}が知り合った人物 id={met.character_id} は、ほかの登場人物でない")
        return
    existing = s.scalars(common_query.character_relations_at_select([character.id], time)).all()
    if any(row.character_1_id == character.id and row.character_2_id == partner.id for row in existing):
        return
    CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=character.id, character_2_id=partner.id, relation=met.relation, text=met.relation, start=time,
        histories=[CharacterRelationHistoryRow(start=time, description=met.history)])).execute(s)
    applied.relations.append(f"{character.name}→{partner.name}: {met.relation}")


def _tie(s: Session, character: Character, tie: RelationTie, cast: dict[int, Character], time: Stamp,
         applied: AppliedOutcomes) -> None:
    """本人から相手への向きの、話の時刻に続いている関係に来歴の行を足す。関係が無ければ足さない(初めての相手は `met`)。"""
    partner = cast.get(tie.character_id)
    if partner is None or partner.id == character.id:
        applied.skipped.append(f"{character.name}との関係の相手 id={tie.character_id} は、ほかの登場人物でない")
        return
    relation = next((row for row in s.scalars(common_query.character_relations_at_select([character.id], time)).all()
                     if row.character_1_id == character.id and row.character_2_id == partner.id), None)
    if relation is None:
        applied.skipped.append(f"{character.name}から{partner.name}への関係が無いので、来歴「{tie.history}」を足さない")
        return
    row = CharacterRelationHistory(character_relation_id=relation.id)
    CharacterRelationHistoryRow(start=time, description=tie.history).write_to(row)
    s.add(row)
    applied.ties.append(f"{character.name}→{partner.name}: {tie.history}")


def apply_outcomes(s: Session, form: OutcomesForm) -> AppliedOutcomes:
    """差分を話の時刻の直後(`outcome_time`)で入れる。来歴は本人だけが知る行にし(ほかの人物の秘密を知ったなら、知った人物の行。秘密を持つ人物の行には
    触れない)、知り合った相手は本人から相手への向きの関係を足す(すでにあれば足さない)。すでに関係のある相手とのあいだに
    起きたことは、その関係の来歴に相手一人につき一行だけ足す。本文を確定してから呼ぶ。"""
    episode = load_episode(s, form.episode_id)
    if episode.start is None or not episode.main_text.strip():
        raise ValueError(f"話 id={episode.id} は時刻か本文が空。本文を確定してから差分を入れる")
    time = outcome_time(episode.start)
    cast = {character.id: character for character in cast_characters(episode)}
    applied = AppliedOutcomes()
    for outcome in form.outcomes:
        character = cast.get(outcome.character_id)
        if character is None:
            applied.skipped.append(f"人物 id={outcome.character_id} は話 id={episode.id} の登場人物でない")
            continue
        for description in outcome.histories:
            if description.strip():
                history = appended_history(CharacterHistoryRow(start=time, description=description), CharacterHistory,
                                           owner=character)
                history.character_id = character.id
                s.add(history)
                applied.histories += 1
        for met in outcome.met:
            _relate(s, character, met, cast, time, applied)
        tied: set[int] = set()
        for tie in outcome.ties:
            if tie.character_id in tied:
                applied.skipped.append(f"{character.name}の関係の来歴は相手一人につき一行。二行目「{tie.history}」は足さない")
                continue
            tied.add(tie.character_id)
            _tie(s, character, tie, cast, time, applied)
        for item in outcome.worn:
            _wear(s, character, item, time, applied)
        for name in outcome.removed:
            _remove(s, character, name, time, applied)
        if outcome.moved_to:
            location_id = _destination(s, episode.location_id, time, outcome.moved_to)
            if location_id is None:
                applied.skipped.append(f"{character.name}の移動先「{outcome.moved_to}」が、名前で一つに決まらない")
            else:
                update_locations(s, [CharacterMove(character_id=character.id, location_id=location_id)], time)
                applied.moves.append(f"{character.name} → {outcome.moved_to}")
        for name in dict.fromkeys(outcome.learned):
            _learn(s, character, name, episode, time, applied)
    changes = [change.model_copy(update={"character_id": outcome.character_id})
               for outcome in form.outcomes for change in outcome.nuance_changes]
    applied.nuances = [f"{cast[row.character_id].name}: {row.situation or row.kind} → {row.text}"
                       for row in apply_nuance_changes(s, changes, cast, time)]
    if form.motivations:
        _motivate(s, form.motivations, cast, time, applied)
    s.flush()
    return applied


def _motivate(s: Session, changes: list[MotivationChange], cast: dict[int, Character], time: Stamp,
              applied: AppliedOutcomes) -> None:
    """指せない行(登場人物でない・話の時刻に効いていない)への増減は `apply_changes` が捨てる。"""
    pointed = [change.motivation_id for change in changes if change.motivation_id is not None]
    added = apply_changes(s, changes, list(cast), time)
    for row in added:
        applied.motivations.append(f"{cast[row.character_id].name}: {row.text}(強さ {row.strength})")
    for row in s.scalars(select(CharacterMotivation).where(CharacterMotivation.id.in_(pointed))).all():
        if row.end == time:
            applied.ended_motivations.append(f"{cast[row.character_id].name}: {row.text}")


class OutcomeMember(Material):
    id: int
    name: str | None = None
    # 話の時刻に身に着けている装いの名前
    worn: list[str] = []
    # 話の時刻に効いている癖と思い込み(同じ中身を書かせず、変わったものを id で指させる)
    nuances: list[NuanceLine] = []


class ReflectMaterial(Material):
    """本文から差分を書かせる材料。本文・時刻・登場人物が無ければ作らない。"""

    episode_id: int
    main_text: str
    cast: list[OutcomeMember]
    destinations: list[str]


class ReflectMaterialSerialized(ReflectMaterial):
    """ai プロンプトが理解しやすい形に整形したレスポンスを行う。"""

    @model_serializer
    def _for_prompt(self) -> dict[str, Any]:
        return {"登場人物": [{"人物id": member.id, "名前": member.name, "今の装い": member.worn,
                          "癖と思い込み": [nuance.for_prompt() for nuance in member.nuances]} for member in self.cast],
                "移動先の候補": self.destinations, "本文": self.main_text}


def reflect_material(s: Session, episode_id: int) -> ReflectMaterial | None:
    episode = load_episode(s, episode_id)
    time = episode.start
    characters = cast_characters(episode)
    if time is None or not episode.main_text.strip() or not characters:
        return None
    return ReflectMaterial(
        episode_id=episode.id, main_text=episode.main_text,
        cast=[OutcomeMember(id=character.id, name=character.name,
                            worn=[skill.name for skill in _worn_skills(s, character.id)
                                  if _active_history(skill, time) is not None],
                            nuances=[NuanceLine.model_validate(row) for row in nuances_at(s, character.id, time)])
              for character in characters],
        destinations=[] if episode.location_id is None else
        [destination.name for destination in move_destinations(s, episode.location_id, time) if destination.name])


def outcomes_draft(ai: AIClient, material: ReflectMaterial) -> list[CharacterOutcome]:
    """AI が答えなければ空(差分は入れない)。"""
    draft = ai.generate(
        "\n".join([ReflectMaterialSerialized.model_validate(material).model_dump_json(indent=2),
                   "登場人物ごとに、この話の差分を返す。"]),
        OutcomesDraft, system=_SYSTEM, style_scope=StyleScope.HISTORY)
    if draft is None:
        logger.warning(f"話 id={material.episode_id} の差分が得られなかったので、人物の設定は変えない")
        return []
    return draft.outcomes
