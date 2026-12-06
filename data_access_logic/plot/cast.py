#!/usr/bin/env python3
"""プロットの登場人物・名前だけ出る人物・場所と、話とプロットの一対一の結び。

登場人物も名前だけ出る人物も、本文を書く前に Claude がプロットから決めて結ぶ(`CastEpisode`・`CommitPlot`)。
本文・プロットの字面からは拾わない(同じ名の別人・語の途中の一致を拾うので)。確定のあとも結び直さない。
"""
from __future__ import annotations

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from db.schema import Character, Episode, Plot, PlotCharacter


def plot_of(s: Session, episode: Episode) -> Plot:
    """話のプロット。まだ無ければ、話の作品・暦・題・時刻で足して結ぶ。"""
    if episode.plot is not None:
        return episode.plot
    if episode.id is None:
        s.flush()
    plot = Plot(story_id=episode.story_id, custom_stamp_id=episode.custom_stamp_id, name=episode.title or "", text="",
                start=episode.start, end=episode.end)
    s.add(plot)
    s.flush()
    episode.plot_id = plot.id
    episode.plot = plot
    s.flush()
    return plot


def cast_characters(plot: Plot | None) -> list[Character]:
    """`plot_characters` と `PlotCharacter.character` を読んだプロットから。"""
    return [] if plot is None else [link.character for link in plot.plot_characters if not link.mentioned]


def mentioned_in(plot: Plot | None) -> list[Character]:
    """`plot_characters` と `PlotCharacter.character` を読んだプロットから。"""
    return [] if plot is None else [link.character for link in plot.plot_characters if link.mentioned]


def _delete(s: Session, query: Select[PlotCharacter]) -> None:
    # 一行ずつ消して、守り(`db/guard.py`)に AI の書き手が作者の結びを消すのを止めさせる
    for row in s.scalars(query).all():
        s.delete(row)
    s.flush()


def set_characters(s: Session, plot_id: int, character_ids: list[int]) -> None:
    """登場人物を置き換える。名前だけ出る人物の行は、登場人物になった人物の分だけ消す。"""
    _delete(s, select(PlotCharacter).where(
        PlotCharacter.plot_id == plot_id,
        or_(PlotCharacter.mentioned.is_(False), PlotCharacter.character_id.in_(character_ids))))
    s.add_all([PlotCharacter(plot_id=plot_id, character_id=character_id)
               for character_id in dict.fromkeys(character_ids)])
    s.flush()


def set_mentions(s: Session, plot_id: int, character_ids: list[int], cast_ids: list[int]) -> None:
    """名前だけ出る人物の行を置き換える。登場人物にもいる人物は除く。"""
    _delete(s, select(PlotCharacter).where(PlotCharacter.plot_id == plot_id, PlotCharacter.mentioned))
    s.add_all([PlotCharacter(plot_id=plot_id, character_id=character_id, mentioned=True)
               for character_id in dict.fromkeys(character_ids) if character_id not in cast_ids])
    s.flush()
