#!/usr/bin/env python3
"""プロットの登場人物・名前だけ出る人物・場所。

登場人物も名前だけ出る人物も、本文を書く前に Claude がプロットから決めて、プロットの口(`CommitPlot`)で結ぶ。
本文・プロットの字面からは拾わない(同じ名の別人・語の途中の一致を拾うので)。確定のあとも結び直さない。
"""
from __future__ import annotations

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from db.schema import Character, Plot, PlotCharacter, PlotSocialGroup


def cast_characters(plot: Plot | None) -> list[Character]:
    """`plot_characters` と `PlotCharacter.character` を読んだプロットから。"""
    return [] if plot is None else [link.character for link in plot.plot_characters if not link.mentioned]


def mentioned_in(plot: Plot | None) -> list[Character]:
    """`plot_characters` と `PlotCharacter.character` を読んだプロットから。"""
    return [] if plot is None else [link.character for link in plot.plot_characters if link.mentioned]


def _delete(s: Session, query: Select[PlotCharacter] | Select[PlotSocialGroup]) -> None:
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


def set_social_groups(s: Session, plot_id: int, social_group_ids: list[int]) -> None:
    """プロットの筋で動く群れを置き換える。"""
    _delete(s, select(PlotSocialGroup).where(PlotSocialGroup.plot_id == plot_id))
    s.add_all([PlotSocialGroup(plot_id=plot_id, social_group_id=group_id) for group_id in dict.fromkeys(social_group_ids)])
    s.flush()


def set_mentions(s: Session, plot_id: int, character_ids: list[int], cast_ids: list[int]) -> None:
    """名前だけ出る人物の行を置き換える。登場人物にもいる人物は除く。"""
    _delete(s, select(PlotCharacter).where(PlotCharacter.plot_id == plot_id, PlotCharacter.mentioned))
    s.add_all([PlotCharacter(plot_id=plot_id, character_id=character_id, mentioned=True)
               for character_id in dict.fromkeys(character_ids) if character_id not in cast_ids])
    s.flush()
