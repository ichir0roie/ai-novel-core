#!/usr/bin/env python3
"""プロットを書く処理。入口(`commit_plot.py`)と GUI の表(`gui/api/tables.py`)が呼ぶ。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint, record_of
from data_access_logic.plot.cast import set_characters, set_mentions
from data_access_logic.plot.form import PlotForm
from data_access_logic.plot.record import PlotRecord
from data_access_logic.query import common_query
from db.schema import Character, Location, Plot, PlotCharacter, Story


def commit_plot(s: Session, form: PlotForm) -> PlotRecord:
    CommitEntrypoint.check_exists(s, Story, form.story_id, "story_id")
    CommitEntrypoint.check_exists(s, Plot, form.parent_plot_id, "parent_plot_id")
    CommitEntrypoint.check_exists(s, Location, form.location_id, "location_id")
    for character_id in [*(form.character_ids or []), *(form.mentioned_character_ids or [])]:
        CommitEntrypoint.check_exists(s, Character, character_id, "character_id")

    if form.id is None:
        if form.story_id is None:
            raise ValueError("新しいプロットには story_id が要る")
        record = Plot(name="", text="")
        s.add(record)
    else:
        record = common_query.get_row(s, Plot, form.id)
    form.write_changes_to(record)
    CommitEntrypoint.finalize(s, record)
    if form.character_ids is not None:
        set_characters(s, record.id, form.character_ids)
    if form.mentioned_character_ids is not None:
        cast_ids = form.character_ids if form.character_ids is not None else list(s.scalars(
            select(PlotCharacter.character_id).where(PlotCharacter.plot_id == record.id, PlotCharacter.mentioned.is_(False))))
        set_mentions(s, record.id, form.mentioned_character_ids, cast_ids)
    return record_of(s, PlotRecord, record)


def check_parent_chain(s: Session, plot_id: int) -> None:
    """親をたどって自分に戻らないか(付け替えで輪ができていないか)。"""
    seen = {plot_id}
    parent_id = s.get_one(Plot, plot_id).parent_plot_id
    while parent_id is not None:
        if parent_id in seen:
            raise ValueError(f"plot_id={plot_id} の親をたどると輪になる")
        seen.add(parent_id)
        parent_id = s.get_one(Plot, parent_id).parent_plot_id
