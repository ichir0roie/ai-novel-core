#!/usr/bin/env python3
"""話と出来事の結び(`episode_event`)。"""
from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, joinedload

from data_access_logic.episode.record import EpisodeEventRecord
from db.schema import Episode, EpisodeEvent, Event


def links_select(episode_id: int | None = None, event_id: int | None = None) -> Select[EpisodeEvent]:
    query = (select(EpisodeEvent)
             .join(EpisodeEvent.event).join(EpisodeEvent.episode)
             .options(joinedload(EpisodeEvent.event), joinedload(EpisodeEvent.episode))
             .order_by(Event.time, Episode.start.nulls_last(), EpisodeEvent.id)
             .execution_options(populate_existing=True))
    if episode_id is not None:
        query = query.where(EpisodeEvent.episode_id == episode_id)
    if event_id is not None:
        query = query.where(EpisodeEvent.event_id == event_id)
    return query


def links_of(s: Session, episode_id: int | None = None, event_id: int | None = None) -> list[EpisodeEventRecord]:
    """出来事の時刻の順。"""
    return [EpisodeEventRecord.model_validate(link) for link in s.scalars(links_select(episode_id, event_id)).all()]
