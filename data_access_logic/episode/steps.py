#!/usr/bin/env python3
"""話の db の段(`data_access_logic/step.py`)。流れ(`data_access_logic/flows/`)が、手元では自分のセッションで、web のセッションでは API 越しに呼ぶ。"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint, record_of
from data_access_logic.episode import brief, episode_memory, outcomes
from data_access_logic.episode import summary as episode_summary
from data_access_logic.episode.outcomes import AppliedOutcomes, OutcomesForm, ReflectMaterial
from data_access_logic.episode.form import EpisodeCommitForm, EpisodeReviseForm
from data_access_logic.episode.models import EpisodeBrief
from data_access_logic.episode.record import EpisodeRecord
from data_access_logic.episode.ruby import rubied_text
from data_access_logic.idea.models import IdeaDraft, QueryVectors
from data_access_logic.step import RowId, db_step
from data_access_logic.summary_targets import SummaryTargets
from data_access_logic.query import common_query
from db.schema import Episode, Plot


class BriefForm(BaseModel):
    episode_id: int
    # プロット・話のセッションの行・今の本文から AI が挙げた、アイデアと照らす語
    keywords: list[IdeaDraft]
    # 語と同じ順の問いのベクトル(`flows/embedding.query_vectors`)
    query_vectors: QueryVectors | None = None


@db_step
def brief_targets(s: Session, form: RowId) -> brief.BriefTargets:
    return brief.brief_targets(s, form.id)


@db_step
def episode_brief(s: Session, form: BriefForm) -> EpisodeBrief:
    return brief.episode_brief(s, form.episode_id, form.keywords, form.query_vectors)


@db_step
def commit_episode(s: Session, form: EpisodeCommitForm) -> EpisodeRecord:
    """話の列(本文・指示)だけを書く。プロットは書かない(プロットの口 `CommitPlot` で書く)。"""
    if form.id is None:
        record = _episode_of_plot(s, form)
        s.add(record)
    else:
        record = common_query.get_row(s, Episode, form.id)
    form.write_changes_to(record)
    if "main_text" in form.model_fields_set:
        record.ruby_text = rubied_text(s, record)
    CommitEntrypoint.finalize(s, record)
    return record_of(s, EpisodeRecord, record)


def _episode_of_plot(s: Session, form: EpisodeCommitForm) -> Episode:
    """`plot_id` のプロットから作る話。話とプロットは一対一なので、話の付いたプロットからは作らない。"""
    plot = common_query.get_row(s, Plot, form.plot_id)
    taken = s.scalar(select(Episode.id).where(Episode.plot_id == plot.id))
    if taken is not None:
        raise ValueError(f"plot_id={plot.id} には話 id={taken} がもう付いている(話とプロットは一対一)")
    return Episode(plot_id=plot.id, plot=plot)


@db_step
def revise_episode(s: Session, form: EpisodeReviseForm) -> EpisodeRecord:
    return commit_episode(s, EpisodeCommitForm(id=form.id, main_text=form.main_text))


@db_step
def reflect_material(s: Session, form: RowId) -> ReflectMaterial | None:
    return outcomes.reflect_material(s, form.id)


@db_step
def apply_outcomes(s: Session, form: OutcomesForm) -> AppliedOutcomes:
    return outcomes.apply_outcomes(s, form)



class EpisodeSummaryScope(BaseModel):
    # 省けばすべての話
    episode_ids: list[int] | None = None


class EpisodeSummaryForm(BaseModel):
    episode_id: int
    source_hash: str
    text: str


@db_step
def stale_summary_sources(s: Session, form: EpisodeSummaryScope) -> list[episode_summary.EpisodeSummarySource]:
    return episode_summary.stale_sources(s, form.episode_ids)


@db_step
def write_summary(s: Session, form: EpisodeSummaryForm) -> None:
    episode_summary.write_summary(s, form.episode_id, form.source_hash, form.text)


@db_step
def cast_episode_targets(s: Session, form: RowId) -> SummaryTargets:
    """話の登場人物の人物役が「居合わせた話」として読む、前の話(要約を揃えておく話)。"""
    return SummaryTargets(episode_ids=episode_memory.cast_past_episode_ids(s, form.id))
