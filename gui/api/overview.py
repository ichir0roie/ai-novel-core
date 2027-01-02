#!/usr/bin/env python3
"""動きの見取り図(`/overview`)の元データ。選んだ章の話・プロットの期間を軸に、その期間の話・プロット(どの作品のものも)と出来事を俯瞰する。

出来事は作品に結ばないので、章に関わらず期間の重なるものをすべて出す。プロットは話の付いたものも付かないものも、
プロット自身の時刻に置く(話は話の時刻に、プロットの子として置く)。
"""
from __future__ import annotations

from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer, joinedload, selectinload

from data_access_logic.query import common_query
from db.schema import Character, Episode, EpisodeEvent, Event, NarouPart, Plot, Story
from db.stamp import Stamp
from gui.api.models import (
    OverviewCharacter, OverviewEpisode, OverviewEvent, OverviewPlot, OverviewResponse,
)


def _text(value: Stamp | None) -> str | None:
    return None if value is None else str(value)


def _window(spans: list[tuple[Stamp, Stamp | None]]) -> tuple[Stamp, Stamp]:
    if not spans:
        raise ValueError("この章には時刻のある話もプロットも無いので、期間を決められない")
    return min(start for start, _ in spans), max(end or start for start, end in spans)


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
        func.coalesce(Episode.end, Episode.start) >= since).order_by(Episode.start, Episode.id)
        .options(*common_query.without_episode_texts())).all()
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
                             selectinload(Plot.plot_social_groups),
                             selectinload(Plot.episode).options(defer(Episode.main_text), defer(Episode.instruction)),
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
            episode_written=plot.episode is not None and plot.episode.letters > 0,
            episode_letters=0 if plot.episode is None else plot.episode.letters,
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

    participant_ids = {*(link.character_id for event in events for link in event.event_characters),
                       *(id_ for plot in plots for id_ in (*plot.character_ids, *plot.mentioned_character_ids))}
    names = dict(s.execute(select(Character.id, Character.name).where(Character.id.in_(participant_ids))).all())

    overview_events = [OverviewEvent(
        id=event.id, name=event.name, start=str(event.time), end=_text(event.end), parent_event_id=event.parent_event_id,
        location_name=None if event.location is None else event.location.name,
        hidden=bool(event.hidden), importance=event.importance, text=event.text or "",
        character_ids=[link.character_id for link in event.event_characters]) for event in events]

    return OverviewResponse(
        story_id=story.id, story_name=story.name, since=str(since), until=str(until),
        episodes=episodes, plots=plots, events=overview_events,
        characters=[OverviewCharacter(id=id_, name=name) for id_, name in sorted(names.items())])
