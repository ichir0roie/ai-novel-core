#!/usr/bin/env python3
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session, joinedload

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.episode.material import load_episode
from data_access_logic.episode.mentions import cast_characters
from data_access_logic.episode.outcomes import WORN_KIND, outcome_time
from data_access_logic.material import Material, Timestamp
from db.schema import (
    Character, CharacterHistory, CharacterLocation, CharacterMotivation, CharacterNuance, CharacterRelation,
    CharacterSkill, CharacterSkillHistory, Episode, EpisodeSummary, IdeaHistory, IdeaHistoryKnower, NuanceKind, Plot,
    PlotCharacter, SocialGroupMember, SocialGroupView,
)
from db.stamp import Stamp


class OutcomeRow(Material):
    # 直す・消す入口に、`kind` の表の行の id として渡す
    id: int
    kind: str
    character: str | None = None
    text: str
    # この話で終えた行(外した物・果たした思い・前の姿・丸ごと嘘になった来歴)。足した行は false
    ended: bool = False


class OutcomeRows(Material):
    episode_id: int
    # 差分の時刻。あとから足す行の `start`・終える行の `end` もこれにする
    time: Timestamp
    summary: str | None = None
    # もう世界に反映した話らしいか。反映の仕上げに要約を作るので、差分の行か要約があれば true。要約は、まだ反映していない本文からも
    # 作られることがある(後の話の準備・古い要約の作り直し)
    reflected: bool
    rows: list[OutcomeRow]


class ReadOutcomes(SessionEntrypoint):
    """話のあとに人物へ入れた差分の行(差分の時刻から効く・終わる行)と、話の要約を読む。

    確定した本文と突き合わせて、食い違う行を id で直すために使う(エージェント `carry-check`)。"""

    def __init__(self, episode_id: int):
        self.episode_id = episode_id

    def execute(self, s: Session) -> OutcomeRows:
        episode = load_episode(s, self.episode_id)
        if episode.start is None:
            raise ValueError(f"話 id={episode.id} は時刻が空で、差分の行を引けない")
        time = outcome_time(episode.start, episode.end)
        written = _written_times(episode.start, episode.end)
        # その前は、話の時刻ちょうどに入れていた。前の話がその時刻に終わっていれば、前の話の差分なので読まない
        times = written if _another_ends_at_start(s, episode) else {*written, episode.start}
        found = [pair for character in cast_characters(episode) for pair in outcome_rows(s, character, episode.start, times)]
        summary = s.scalar(select(EpisodeSummary.text).where(EpisodeSummary.episode_id == episode.id))
        return OutcomeRows(
            episode_id=episode.id, time=time, summary=summary, rows=[row for _, row in found],
            # 話の時刻ちょうどの行は、話の前から決まっていたこととしても足されるので、印に数えない
            reflected=summary is not None or any(at in written for at, _ in found))


def _written_times(start: Stamp, end: Stamp | None) -> set[Stamp]:
    """差分を入れた時刻。期間のある話の差分も、前は話の時刻の直後に入れていた。"""
    return {outcome_time(start, end), outcome_time(start, None)}


# 差分を二度入れると、行が重なる種別。ほか(装い・外見・関係など)は、同じ中身なら足さない
_DOUBLED_KINDS = {"来歴", "関係の来歴", "モチベーション", *(kind.value for kind in NuanceKind)}


def applied_rows(s: Session, episode_id: int, character_ids: set[int]) -> list[OutcomeRow]:
    """`character_ids` の登場人物に、この話の差分の時刻から始まる行のうち、差分を二度入れると重なる種別の行。"""
    episode = load_episode(s, episode_id)
    if episode.start is None:
        return []
    times = _written_times(episode.start, episode.end)
    return [row for character in cast_characters(episode) if character.id in character_ids
            for _, row in outcome_rows(s, character, episode.start, times) if row.kind in _DOUBLED_KINDS and not row.ended]


def _another_ends_at_start(s: Session, episode: Episode) -> bool:
    """この話の登場人物が出る別の話が、この話の時刻ちょうどに終わるか。"""
    return bool(s.scalar(select(exists().where(
        Episode.plot_id == Plot.id, Plot.id != episode.plot_id, Plot.end == episode.start,
        PlotCharacter.plot_id == Plot.id, PlotCharacter.mentioned.is_(False),
        PlotCharacter.character_id.in_([character.id for character in cast_characters(episode)])))))


def _described(text: str | None) -> str:
    return f" / 説明: {text}" if text else ""


def outcome_rows(s: Session, character: Character, start: Stamp, times: set[Stamp]) -> Iterator[tuple[Stamp | None, OutcomeRow]]:
    """差分の行と、その行が効き始める(終えた行なら終わる)時刻。"""
    def row(kind: str, id_: int, text: str, since: Stamp | None, until: Stamp | None = None) -> tuple[Stamp | None, OutcomeRow]:
        ended = until in times
        return until if ended else since, OutcomeRow(id=id_, kind=kind, character=character.name, text=text, ended=ended)

    for history in s.scalars(select(CharacterHistory).where(
            CharacterHistory.character_id == character.id,
            or_(CharacterHistory.start.in_(times), CharacterHistory.end.in_(times))).order_by(CharacterHistory.id)):
        yield row("来歴", history.id, history.description, history.start, history.end)
    # 相手は名前だけを引く(人物の行で読むと、相手の来歴まで全部付いてくる)
    for relation, partner in s.execute(
            select(CharacterRelation, Character.name).join(Character, Character.id == CharacterRelation.character_2_id)
            .where(CharacterRelation.character_1_id == character.id).order_by(CharacterRelation.id)):
        if relation.start in times:
            # 差分から足した関係の説明は、関係の名前と同じ文になっている
            text = relation.text if relation.text != relation.relation else ""
            yield row("関係", relation.id, f"{partner}: {relation.relation}{_described(text)}", relation.start)
        for tie in relation.histories:
            if tie.start in times:
                yield row("関係の来歴", tie.id, f"{partner}: {tie.description}", tie.start)
    for motivation in s.scalars(select(CharacterMotivation).where(
            CharacterMotivation.character_id == character.id,
            or_(CharacterMotivation.start.in_(times), CharacterMotivation.end.in_(times))).order_by(CharacterMotivation.id)):
        yield row("モチベーション", motivation.id, f"{motivation.text}(強さ {motivation.strength})", motivation.start, motivation.end)
    for nuance in s.scalars(select(CharacterNuance).where(
            CharacterNuance.character_id == character.id,
            or_(CharacterNuance.start.in_(times), CharacterNuance.end.in_(times))).order_by(CharacterNuance.id)):
        yield row(nuance.kind, nuance.id, f"{nuance.situation} → {nuance.text}" if nuance.situation else nuance.text,
                  nuance.start, nuance.end)
    for name, worn in s.execute(select(CharacterSkill.name, CharacterSkillHistory).join(
            CharacterSkillHistory, CharacterSkillHistory.character_skill_id == CharacterSkill.id).where(
            CharacterSkill.character_id == character.id, CharacterSkill.kind == WORN_KIND,
            or_(CharacterSkillHistory.start.in_(times), CharacterSkillHistory.end.in_(times)))
            .order_by(CharacterSkillHistory.id)):
        yield row(WORN_KIND, worn.id, f"{name}: {worn.description}", worn.start, worn.end)
    for look in character.parameters:
        if look.start in times and look.appearance:
            yield row("外見", look.id, look.appearance, look.start)
    for stay in s.scalars(select(CharacterLocation).where(
            CharacterLocation.character_id == character.id, CharacterLocation.start.in_(times))
            .options(joinedload(CharacterLocation.location)).execution_options(populate_existing=True)):
        yield row("居場所", stay.id, stay.location.name or "", stay.start)
    for member in s.scalars(select(SocialGroupMember).where(SocialGroupMember.character_id == character.id)
                            .options(joinedload(SocialGroupMember.group)).order_by(SocialGroupMember.id)
                            .execution_options(populate_existing=True)):
        terms = [term for term in member.terms if term.start in times]
        if terms or not times.isdisjoint({member.start, member.end}):
            roles = "・".join(term.role for term in terms) or "成員"
            yield row("所属", member.id, f"{member.group.name}: {roles}{_described(member.text)}",
                      terms[0].start if terms else member.start, member.end)
    # 知る相手は、話の途中の時刻でも、本文を書く前のプロットからも足されるので、時刻を付けない
    for idea in s.scalars(select(IdeaHistory).join(IdeaHistoryKnower).where(
            IdeaHistoryKnower.knower_id == character.id,
            IdeaHistoryKnower.start.between(start, max(times))).order_by(IdeaHistory.id)):
        yield row("知った呼び名", idea.id, idea.name, None)
    for view in s.scalars(select(SocialGroupView).where(
            SocialGroupView.character_id == character.id, SocialGroupView.start.in_(times))
            .options(joinedload(SocialGroupView.group)).order_by(SocialGroupView.id)
            .execution_options(populate_existing=True)):
        yield row("知った群れ", view.id, view.called or view.group.public_name or view.group.name, view.start)
