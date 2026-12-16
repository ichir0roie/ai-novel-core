#!/usr/bin/env python3
"""動きの見取り図(`/overview`)の元データ。選んだ章の話・プロットの期間を軸に、その期間の話・プロット(どの作品のものも)と出来事を俯瞰する。

出来事は作品に結ばないので、章に関わらず期間の重なるものをすべて出す。プロットは話の付いたものも付かないものも、
プロット自身の時刻に置く(話は話の時刻に、プロットの子として置く)。
"""
from __future__ import annotations

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from data_access_logic.query import common_query
from db.schema import Character, Episode, EpisodeEvent, Event, Expansion, NarouPart, Plot, Story
from db.stamp import Stamp
from gui.api.models import (
    OverviewCharacter, OverviewEpisode, OverviewEvent, OverviewPlot, OverviewResponse, OverviewSize,
)

# 人物モードが展開に残す、居合わせて互いに応じた相手の見出し(`flows/act.py` の `MET_HEAD`)
_DIALOGUE_HEAD = "居合わせた相手とのやり取り:"


def _text(value: Stamp | None) -> str | None:
    return None if value is None else str(value)


def _window(spans: list[tuple[Stamp, Stamp | None]]) -> tuple[Stamp, Stamp]:
    if not spans:
        raise ValueError("この章には時刻のある話もプロットも無いので、期間を決められない")
    return min(start for start, _ in spans), max(end or start for start, end in spans)


def _invited_names(prompt: str) -> list[str]:
    if _DIALOGUE_HEAD not in prompt:
        return []
    lines = prompt.split(_DIALOGUE_HEAD, 1)[1].splitlines()
    return [line[2:].split(":", 1)[0] for line in lines if line.startswith("- ") and ":" in line]


def overview(s: Session, story_id: int, since: Stamp | None = None, until: Stamp | None = None) -> OverviewResponse:
    """`since`〜`until` に掛かる話・プロットと出来事。省いた端は章の話・プロットの始まり・終わり。画面は章の期間だけを軸に並べる"""
    story = common_query.get_row(s, Story, story_id)
    chapter_ids = common_query.descendant_story_ids(s, story_id)
    # 話の時刻は話のプロットの時刻なので、プロットだけを見る
    spans = s.execute(select(Plot.start, Plot.end).where(Plot.story_id.in_(chapter_ids), Plot.start.is_not(None))).all()
    chapter_since, chapter_until = _window([(start, end) for start, end in spans if start is not None])
    since = since or chapter_since
    until = until or chapter_until

    found = s.scalars(select(Episode).where(
        Episode.start.is_not(None), Episode.start <= until,
        func.coalesce(Episode.end, Episode.start) >= since).order_by(Episode.start, Episode.id)).all()
    story_names = dict(s.execute(select(Story.id, Story.name)
                                 .where(Story.id.in_({episode.story_id for episode in found}))).all())
    linked: dict[int, list[int]] = defaultdict(list)
    for episode_id, event_id in s.execute(
            select(EpisodeEvent.episode_id, EpisodeEvent.event_id)
            .where(EpisodeEvent.episode_id.in_([episode.id for episode in found])).order_by(EpisodeEvent.id)).all():
        linked[episode_id].append(event_id)
    episodes = [OverviewEpisode(id=episode.id, title=episode.title, start=str(episode.start), end=_text(episode.end),
                                story_id=episode.story_id, story_name=story_names.get(episode.story_id),
                                in_story=episode.story_id in chapter_ids, plot_id=episode.plot_id, event_ids=linked[episode.id])
                for episode in found if episode.start is not None]

    found_plots = s.scalars(
        select(Plot).options(selectinload(Plot.parent_links), selectinload(Plot.plot_characters),
                             selectinload(Plot.plot_social_groups), selectinload(Plot.episode),
                             joinedload(Plot.location))
        .where(Plot.start.is_not(None), Plot.start <= until, func.coalesce(Plot.end, Plot.start) >= since)
        .order_by(Plot.start, Plot.id).execution_options(populate_existing=True)).all()
    posted = set(s.scalars(select(NarouPart.episode_id).where(
        NarouPart.episode_id.in_([plot.episode.id for plot in found_plots if plot.episode is not None]))).all())
    plots = []
    for plot in found_plots:
        assert plot.start is not None
        plots.append(OverviewPlot(
            id=plot.id, name=plot.name, start=str(plot.start), end=_text(plot.end),
            parent_plot_ids=[link.parent_plot_id for link in plot.parent_links], episode_id=None if plot.episode is None else plot.episode.id,
            episode_written=plot.episode is not None and bool(plot.episode.main_text),
            episode_posted=plot.episode is not None and plot.episode.id in posted,
            story_id=plot.story_id, in_story=plot.story_id in chapter_ids,
            location_id=plot.location_id, location_name=None if plot.location is None else plot.location.name, text=plot.text,
            character_ids=[link.character_id for link in plot.plot_characters if not link.mentioned],
            mentioned_character_ids=[link.character_id for link in plot.plot_characters if link.mentioned],
            social_group_ids=[link.social_group_id for link in plot.plot_social_groups]))

    events = s.scalars(
        select(Event).options(selectinload(Event.event_characters), joinedload(Event.location))
        .where(Event.time <= until, func.coalesce(Event.end, Event.time) >= since)
        .order_by(Event.time, Event.id)
        .execution_options(populate_existing=True)).all()

    expansions = {expansion.id: expansion for expansion in s.scalars(
        select(Expansion).where(Expansion.id.in_({event.expansion_id for event in events if event.expansion_id}))).all()}

    participant_ids = {*(link.character_id for event in events for link in event.event_characters),
                       *(id_ for plot in plots for id_ in (*plot.character_ids, *plot.mentioned_character_ids))}
    names = dict(s.execute(select(Character.id, Character.name).where(Character.id.in_(participant_ids))).all())

    overview_events = []
    for event in events:
        ids = [link.character_id for link in event.event_characters]
        expansion = None if event.expansion_id is None else expansions.get(event.expansion_id)
        invited = [] if expansion is None else [
            id_ for id_ in ids if id_ != expansion.actor_id and names.get(id_) in _invited_names(expansion.prompt)]
        overview_events.append(OverviewEvent(
            id=event.id, name=event.name, start=str(event.time), end=_text(event.end), parent_event_id=event.parent_event_id,
            location_name=None if event.location is None else event.location.name,
            hidden=bool(event.hidden), importance=event.importance, text=event.text or "", character_ids=ids,
            expansion_id=None if expansion is None else expansion.id,
            actor_id=None if expansion is None else expansion.actor_id, invited_ids=invited,
            expansion_summary=None if expansion is None else expansion.summary,
            expansion_prompt=None if expansion is None else expansion.prompt,
            size=OverviewSize(people=len(ids), total=len(ids))))

    return OverviewResponse(
        story_id=story.id, story_name=story.name, chapter_since=str(chapter_since), chapter_until=str(chapter_until),
        since=str(since), until=str(until), episodes=episodes, plots=plots, events=overview_events,
        characters=[OverviewCharacter(id=id_, name=name) for id_, name in sorted(names.items())])
