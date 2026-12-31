#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode.material import load_episode
from data_access_logic.episode.mentions import cast_characters
from data_access_logic.episode.outcomes import WORN_KIND, outcome_time
from data_access_logic.episode.read_outcomes import outcome_rows
from data_access_logic.material import Material, Timestamp
from data_access_logic.query import common_query
from db.schema import (
    Character, CharacterHistory, CharacterLocation, CharacterMotivation, CharacterNuance, CharacterParameter,
    CharacterRelation, CharacterRelationHistory, CharacterSkill, CharacterSkillHistory, Episode, IdeaHistoryKnower,
    NuanceKind, Plot, PlotCharacter, SocialGroupView,
)
from db.stamp import Stamp

_TABLES = {
    "来歴": CharacterHistory, "関係": CharacterRelation, "関係の来歴": CharacterRelationHistory, "モチベーション": CharacterMotivation,
    **{kind.value: CharacterNuance for kind in NuanceKind}, WORN_KIND: CharacterSkillHistory, "外見": CharacterParameter,
    "居場所": CharacterLocation, "知った群れ": SocialGroupView}
_PARAMETER_KEYS = {"id", "character_id", "start", "appearance", "created_at", "updated_at"}


class ClearedOutcomes(Material):
    episode_id: int
    time: Timestamp
    # false なら試し(下の行は、`apply` を付けると変わる行)
    applied: bool
    deleted: list[str] = []
    # この話で終えていたのを、続いている行に戻したもの
    reopened: list[str] = []
    # 触らないので、要れば id で直すもの
    kept: list[str] = []


class ClearOutcomes(CommitEntrypoint):
    """話をプロットから作り直すとき、前の本文から入れた差分の行を外す。足した行は消し、終えた行は続いている行に戻す。

    `apply` を付けなければ、何が変わるかを返すだけで書かない。差分の時刻の行を引くので、同じ時刻に手で足した行も当たる。
    群れの出入りと、後の話の来歴が付いた関係は触らずに `kept` に返す。差分が書き換えた前からの行の文と、群れ以外の知る相手のうち
    差分の時刻でないものは、元が分からないので戻さない。"""

    def __init__(self, episode_id: int, apply: bool = False):
        self.episode_id = episode_id
        self.apply = apply

    def execute(self, s: Session) -> ClearedOutcomes:
        episode = load_episode(s, self.episode_id)
        if episode.start is None:
            raise ValueError(f"話 id={episode.id} は時刻が空で、差分の行を引けない")
        time = outcome_time(episode.start, episode.end)
        # 期間のある話の差分も、前は話の時刻の直後に入れていた。話の時刻ちょうどの行は、話の前から決まっていたことと
        # 見分けられないので外さない
        times = {time, outcome_time(episode.start, None)}
        cast = cast_characters(episode)
        _refuse_shared_times(s, episode, [character.id for character in cast], times)
        cleared = ClearedOutcomes(episode_id=episode.id, time=time, applied=self.apply)
        for character in cast:
            self._clear(s, character, episode.start, times, cleared)
        if self.apply:
            s.flush()
        return cleared

    def _clear(self, s: Session, character: Character, start: Stamp, times: set[Stamp], cleared: ClearedOutcomes) -> None:
        # 呼び名の行はほかの人物も使うので消さず、下で知る相手だけを外す
        for _, found in outcome_rows(s, character, start, times):
            if found.kind == "知った呼び名":
                continue
            label = f"{found.kind} id={found.id} {character.name}: {found.text}"
            if found.kind not in _TABLES:
                cleared.kept.append(label)
                continue
            row = common_query.get_row(s, _TABLES[found.kind], found.id)
            if found.ended and row.start not in times:
                cleared.reopened.append(label)
                if self.apply:
                    row.end = None
            elif isinstance(row, CharacterRelation) and any(tie.start not in times for tie in row.histories):
                cleared.kept.append(f"{label}(ほかの時刻の来歴が付いている)")
            else:
                cleared.deleted.append(label)
                if self.apply:
                    _delete(s, row)
        for left in s.scalars(select(CharacterLocation).where(
                CharacterLocation.character_id == character.id, CharacterLocation.end.in_(times),
                CharacterLocation.start.is_(None) | CharacterLocation.start.not_in(times))):
            cleared.reopened.append(f"居場所 id={left.id} {character.name}: 場所 id={left.location_id}")
            if self.apply:
                left.end = None
        for knower in s.scalars(select(IdeaHistoryKnower).where(
                IdeaHistoryKnower.knower_id == character.id, IdeaHistoryKnower.start.in_(times))):
            cleared.deleted.append(f"呼び名を知ること {character.name}: 呼び名 id={knower.idea_history_id}")
            if self.apply:
                s.delete(knower)


def _delete(s: Session, row: object) -> None:
    if isinstance(row, CharacterParameter) and any(
            getattr(row, key) is not None for key in row.__table__.columns.keys() if key not in _PARAMETER_KEYS):
        row.appearance = None
        return
    if isinstance(row, CharacterSkillHistory):
        skill = common_query.get_row(s, CharacterSkill, row.character_skill_id)
        # 差分で足した装いは、来歴の行が無くなれば、身に着けたことの無い物になる
        if all(history.id == row.id for history in skill.histories):
            s.delete(skill)
            return
    s.delete(row)


def _refuse_shared_times(s: Session, episode: Episode, cast_ids: list[int], times: set[Stamp]) -> None:
    others = s.execute(select(Episode.id, Plot.start, Plot.end).join(Plot, Plot.id == Episode.plot_id).where(
        Plot.id != episode.plot_id, Plot.start.is_not(None), Plot.start <= max(times), Episode.main_text != "",
        Plot.id.in_(select(PlotCharacter.plot_id).where(
            PlotCharacter.character_id.in_(cast_ids), PlotCharacter.mentioned.is_(False))))).all()
    shared = [id_ for id_, start, end in others if times & {outcome_time(start, end), outcome_time(start, None)}]
    if shared:
        raise ValueError(f"話 id={episode.id} と差分の時刻が同じ話がある(id={shared})。どちらの行か分からないので、"
                         "`ReadOutcomes` で読んで一行ずつ消す")
