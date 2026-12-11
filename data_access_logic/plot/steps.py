#!/usr/bin/env python3
"""プロットを書く処理。入口(`commit_plot.py`)と GUI の表(`gui/api/tables.py`)が呼ぶ。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint, record_of
from data_access_logic.plot.cast import set_characters, set_mentions, set_social_groups
from data_access_logic.plot.chain import set_parents
from data_access_logic.plot.form import PlotForm
from data_access_logic.plot.record import PlotRecord
from data_access_logic.query import common_query
from db.schema import Character, Location, Plot, PlotCharacter, SocialGroup, Story


def commit_plot(s: Session, form: PlotForm) -> PlotRecord:
    CommitEntrypoint.check_exists(s, Story, form.story_id, "story_id")
    for parent_id in form.parent_plot_ids or []:
        CommitEntrypoint.check_exists(s, Plot, parent_id, "parent_plot_ids")
    CommitEntrypoint.check_exists(s, Location, form.location_id, "location_id")
    for character_id in [*(form.character_ids or []), *(form.mentioned_character_ids or [])]:
        CommitEntrypoint.check_exists(s, Character, character_id, "character_id")
    for group_id in form.social_group_ids or []:
        CommitEntrypoint.check_exists(s, SocialGroup, group_id, "social_group_ids")

    if form.id is None:
        if form.story_id is None:
            raise ValueError("新しいプロットには story_id が要る")
        record = Plot(name="", text="")
        s.add(record)
    else:
        record = common_query.get_row(s, Plot, form.id)
    form.write_changes_to(record)
    CommitEntrypoint.finalize(s, record)
    if form.parent_plot_ids is not None:
        set_parents(s, record.id, form.parent_plot_ids)
    if form.character_ids is not None:
        set_characters(s, record.id, form.character_ids)
    if form.mentioned_character_ids is not None:
        cast_ids = form.character_ids if form.character_ids is not None else list(s.scalars(
            select(PlotCharacter.character_id).where(PlotCharacter.plot_id == record.id, PlotCharacter.mentioned.is_(False))))
        set_mentions(s, record.id, form.mentioned_character_ids, cast_ids)
    if form.social_group_ids is not None:
        set_social_groups(s, record.id, form.social_group_ids)
    return record_of(s, PlotRecord, record)
