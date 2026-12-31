#!/usr/bin/env python3
"""話のあとに、登場人物ごとの差分(この話で起きたこと・知ったこと、知り合った相手、身に着けた・外した物、移った住まい)を、
AI を挟まずに db へ入れる(`data_access_logic/readme.md` の「話の差分」)。
モチベーションの増減も、人物モードと同じ形(`character/motivations.py` の `apply_changes`)で入れる。

差分は、話を書くセッションが確定した本文から全員分を書く(`tool.episode_session close`)。
当てられない値(装いに無い物・候補に無い場所・登場人物でない相手)は入れずに `skipped` に返し、損失として許す。
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from data_access_logic.character.commit_character_relation import CommitCharacterRelation
from data_access_logic.character.commit_character_skill import CommitCharacterSkill
from data_access_logic.character.motivations import apply_changes
from data_access_logic.character.form import CharacterRelationCreateForm, CharacterSkillCreateForm
from data_access_logic.character.moves import move_destinations, update_locations
from data_access_logic.character.nuances import apply_nuance_changes
from data_access_logic.character.parameters import parameters_at
from data_access_logic.character.record import (
    CharacterHistoryRow, CharacterMove, CharacterRelationHistoryRow, CharacterSkillHistoryRow, MotivationChange,
)
from data_access_logic.episode.material import load_episode
from data_access_logic.episode.mentions import cast_characters
from data_access_logic.event.progress_models import NuanceChangeDraft
from data_access_logic.idea.models import normalized
from data_access_logic.material import Material
from data_access_logic.query import common_query
from data_access_logic.query.period import alive_at, dated_alive_at
from data_access_logic.social_group import membership
from data_access_logic.social_group.commit_social_group_view import CommitSocialGroupView
from data_access_logic.social_group.form import SocialGroupViewCreateForm
from db.child_lists import appended_history
from db.schema import (
    Character, CharacterHistory, CharacterMotivation, CharacterParameter, CharacterRelation, CharacterRelationHistory,
    CharacterSkill, CharacterSkillHistory, Episode, Idea, IdeaHistory, IdeaHistoryKnower, Location, SocialGroup,
    SocialGroupView,
)
from db.stamp import Stamp

WORN_KIND = "装い"


def outcome_time(start: Stamp, end: Stamp | None) -> Stamp:
    """話の差分を書く時刻。話の終わりにする。始まりで書くと、何か月も続く話のあいだに始まる別の話の人物役が、まだ起きていない結果を
    知っていることになる。終わりが空なら、話の時刻の直後。話の時刻ちょうどに書くと、その話を演じ直す人物役(話の時刻までの行を読む)に、
    演じ終えた結果が前もって知っていたこととして混ざる。"""
    return end if end is not None and end > start else start.plus_seconds(1)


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


class StaleLine(BaseModel):
    """この話で嘘になった、本人の来歴か、本人からの関係の来歴の行。人物役は行の id を読まないので、行の頭の文で指す。"""
    model_config = ConfigDict(extra="forbid")

    line: str = Field(min_length=1, description="嘘になった行の頭(読んだとおりに 30 字ほど)")
    rest: str = Field(description="嘘でない所だけを残した文。丸ごと嘘なら空")


class CharacterOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character_id: int = Field(description="人物id")
    histories: list[str] = Field(default=[], description="この話で本人の何が変わったかの来歴の行。一つの変わり目につき一行")
    met: list[MetCharacter] = Field(default=[], description="この話で初めて知り合った相手")
    ties: list[RelationTie] = Field(
        default=[], description="すでに関係のある相手とのあいだで、この話で起き、次に会ったときの態度が変わること。相手一人につき一行")
    worn: list[WornItem] = Field(default=[], description="この話で身に着けた・手にした、人から見て分かる物")
    removed: list[str] = Field(default=[], description="この話で外した・手放した・壊れた物の名前(今の装いの名前)")
    appearance: str | None = Field(default=None, description="髪・顔など体の見た目が変わったときだけ、今の外見の全文。変わっていなければ空")
    moved_to: str | None = Field(default=None, description="住まい・拠点を移した先の場所の名前。移していなければ空")
    learned: list[str] = Field(
        default=[], description="この話で初めて知った物事・制度・言葉の名前(作中の呼び名)。人の名前と地名は入れない")
    nuance_changes: list[NuanceChangeDraft] = Field(
        default=[], description="この話で新しく見えた・変わった、この人物の癖と思い込み。character_id はこの人物")
    stale: list[StaleLine] = Field(default=[], description="この話で嘘になった、前からの来歴・関係の来歴の行")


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
    # 「人物: 今の外見」
    looks: list[str] = []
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
    # 「人物: 前の文 → 後の文」。この話で嘘になったので直した、前からの行
    corrected: list[str] = []
    # 当てられずに入れなかったもの
    skipped: list[str] = []


def _worn_skills(s: Session, character_id: int) -> list[CharacterSkill]:
    return [skill for skill in s.scalars(common_query.character_skills_select(character_id)).all()
            if skill.kind == WORN_KIND]


def _active_history(skill: CharacterSkill, time: Stamp) -> CharacterSkillHistory | None:
    return next((history for history in skill.histories if history.covers(time)), None)


def _wear(s: Session, character: Character, item: WornItem, time: Stamp, applied: AppliedOutcomes) -> None:
    """同じ名前の装いがあれば、着けた行を足す。着けたままで姿が変わっていれば、前の姿の行を終えてから足す(同じ姿なら何もしない)。
    無ければ装いを足す。"""
    skill = next((skill for skill in _worn_skills(s, character.id) if skill.name == item.name), None)
    row = CharacterSkillHistoryRow(start=time, description=item.description)
    if skill is None:
        CommitCharacterSkill(CharacterSkillCreateForm(
            character_id=character.id, name=item.name, kind=WORN_KIND, text=item.description, histories=[row])).execute(s)
    else:
        active = _active_history(skill, time)
        if active is not None and active.description == item.description:
            return
        if active is not None and active.start == time:
            active.description = item.description
        else:
            if active is not None:
                active.end = time
            history = appended_history(row, CharacterSkillHistory, owner=character)
            history.character_skill_id = skill.id
            s.add(history)
    applied.worn.append(f"{character.name}: {item.name}")


def _remove(s: Session, character: Character, name: str, time: Stamp, applied: AppliedOutcomes) -> None:
    skill = next((skill for skill in _worn_skills(s, character.id) if skill.name == name), None)
    history = None if skill is None else _active_history(skill, time)
    if history is None:
        applied.skipped.append(f"{character.name}の外した物「{name}」は、今の装いに無い")
        return
    history.end = time
    applied.removed.append(f"{character.name}: {name}")


def _look(character: Character, appearance: str, time: Stamp, applied: AppliedOutcomes) -> None:
    """外見を、差分の時刻から効く行で変える(ほかの値は、この行では決めない)。"""
    if parameters_at(character, time).appearance == appearance:
        return
    row = next((row for row in character.parameters if row.start == time), None)
    if row is None:
        row = CharacterParameter(start=time)
        character.parameters.append(row)
    row.appearance = appearance
    applied.looks.append(f"{character.name}: {appearance}")


def _destination(s: Session, location_id: int | None, time: Stamp, name: str) -> int | None:
    """話の場所から届く移動先の候補のうち、名前の同じ場所。候補に無ければ、名前の同じ場所が一つだけのときその場所。"""
    if location_id is not None:
        for destination in move_destinations(s, location_id, time):
            if destination.name == name:
                return destination.id
    found = s.scalars(select(Location.id).where(Location.name == name)).all()
    return found[0] if len(found) == 1 else None


def _learn(s: Session, character: Character, name: str, episode: Episode, time: Stamp, applied: AppliedOutcomes) -> None:
    """差分の時刻・話の場所で効くアイデアの呼び名のうち、呼び名か本質の名前が `name` と同じ行の知る相手に入れる。"""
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
    """アイデアに当たらない語が、作品の道筋にあって差分の時刻に続いている群れの名前か表の名に一つだけ当たれば、その人物が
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
    # 別の呼び名で知っていた群れは、見方を保ったまま呼び名だけを差分の時刻で替える(前の話を演じ直す人物役には前の呼び名が渡る)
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
    """本人から相手への向きの、差分の時刻に続いている関係に来歴の行を足す。関係が無ければ足さない(初めての相手は `met`)。"""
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


# 行の頭の文をこの長さで突き合わせる。短いと別の行にも当たり、長いと写し違いで当たらない。写された頭には、人物役の材料で付く
# 「11か月前から、持ち物: 」(12 字ほど。`character/knowledge.py` の `_history_line`)も入るので、その分を足した長さを写させる
_LINE_HEAD = 12


def _own_lines(s: Session, character: Character, time: Stamp) -> list[CharacterHistory | CharacterRelationHistory]:
    """差分の時刻に効いている、本人の来歴と、本人からの関係の来歴の行。"""
    histories = s.scalars(select(CharacterHistory).where(CharacterHistory.character_id == character.id)).all()
    ties = s.scalars(select(CharacterRelationHistory).join(
        CharacterRelation, CharacterRelation.id == CharacterRelationHistory.character_relation_id)
        .where(CharacterRelation.character_1_id == character.id)).all()
    return [row for row in [*histories, *ties] if row.covers(time) and row.start != time]


def _correct(s: Session, character: Character, stale: StaleLine, time: Stamp, applied: AppliedOutcomes) -> None:
    """前からの行のうち、この話で嘘になった所を除く。残る文は前の話の時刻でも本当なので、行を分けずに書き換える。丸ごと嘘に
    なった来歴は、前の話を演じ直す人物役には要るので、消さずに差分の時刻で終える(関係の来歴の行には終わりが無いので知らせるだけ)。"""
    found = [row for row in _own_lines(s, character, time) if row.description[:_LINE_HEAD] in stale.line]
    if len(found) != 1:
        applied.skipped.append(f"{character.name}の古くなった行「{stale.line}」は、一つに決まらない({len(found)} 行)")
        return
    row, before = found[0], found[0].description
    if stale.rest.strip():
        row.description = stale.rest
    elif isinstance(row, CharacterHistory):
        row.end = time
    else:
        applied.skipped.append(f"{character.name}の関係の来歴「{before}」は丸ごと古い。消すかを決める(行の id={row.id})")
        return
    applied.corrected.append(f"{character.name}: {before} → {stale.rest or '(終えた)'}")


def apply_outcomes(s: Session, form: OutcomesForm) -> AppliedOutcomes:
    """差分を話の終わり(`outcome_time`)で入れる。来歴は本人だけが知る行にし(ほかの人物の秘密を知ったなら、知った人物の行。秘密を持つ人物の行には
    触れない)、知り合った相手は本人から相手への向きの関係を足す(すでにあれば足さない)。すでに関係のある相手とのあいだに
    起きたことは、その関係の来歴に相手一人につき一行だけ足す。本文を確定してから呼ぶ。"""
    episode = load_episode(s, form.episode_id)
    if episode.start is None or not episode.main_text.strip():
        raise ValueError(f"話 id={episode.id} は時刻か本文が空。本文を確定してから差分を入れる")
    time = outcome_time(episode.start, episode.end)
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
        if outcome.appearance:
            _look(character, outcome.appearance, time, applied)
        if outcome.moved_to:
            location_id = _destination(s, episode.location_id, time, outcome.moved_to)
            if location_id is None:
                applied.skipped.append(f"{character.name}の移動先「{outcome.moved_to}」が、名前で一つに決まらない")
            else:
                update_locations(s, [CharacterMove(character_id=character.id, location_id=location_id)], time)
                applied.moves.append(f"{character.name} → {outcome.moved_to}")
        for name in dict.fromkeys(outcome.learned):
            _learn(s, character, name, episode, time, applied)
        for stale in outcome.stale:
            _correct(s, character, stale, time, applied)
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
    """指せない行(登場人物でない・差分の時刻に効いていない)への増減は `apply_changes` が捨てる。"""
    pointed = [change.motivation_id for change in changes if change.motivation_id is not None]
    added = apply_changes(s, changes, list(cast), time)
    for row in added:
        applied.motivations.append(f"{cast[row.character_id].name}: {row.text}(強さ {row.strength})")
    for row in s.scalars(select(CharacterMotivation).where(CharacterMotivation.id.in_(pointed))).all():
        if row.end == time:
            applied.ended_motivations.append(f"{cast[row.character_id].name}: {row.text}")
