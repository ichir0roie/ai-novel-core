#!/usr/bin/env python3
"""プロットの登場人物・名前だけ出る人物・場所。

登場人物も名前だけ出る人物も、本文を書く前に Claude がプロットから決めて、プロットの口(`CommitPlot`。一人ずつ結ぶ・外すなら
`LinkPlot`・`UnlinkPlot`)で結ぶ。
本文・プロットの字面からは拾わない(同じ名の別人・語の途中の一致を拾うので)。確定のあとも結び直さない。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.schema import Character, Plot, PlotCharacter, PlotSocialGroup


def cast_characters(plot: Plot | None) -> list[Character]:
    """`plot_characters` と `PlotCharacter.character` を読んだプロットから。"""
    return [] if plot is None else [link.character for link in plot.plot_characters if not link.mentioned]


def mentioned_in(plot: Plot | None) -> list[Character]:
    """`plot_characters` と `PlotCharacter.character` を読んだプロットから。"""
    return [] if plot is None else [link.character for link in plot.plot_characters if link.mentioned]


def _links(s: Session, plot_id: int) -> list[PlotCharacter]:
    return list(s.scalars(select(PlotCharacter).where(PlotCharacter.plot_id == plot_id)).all())


def add_characters(s: Session, plot_id: int, character_ids: list[int]) -> None:
    """登場人物に足す。名前だけ出る人物だった行は、登場人物の行に変える。もう登場人物なら何もしない。"""
    by_character = {row.character_id: row for row in _links(s, plot_id)}
    for character_id in dict.fromkeys(character_ids):
        row = by_character.get(character_id)
        if row is None:
            s.add(PlotCharacter(plot_id=plot_id, character_id=character_id))
        elif row.mentioned:
            row.mentioned = False
    s.flush()


def add_mentions(s: Session, plot_id: int, character_ids: list[int]) -> None:
    """名前だけ出る人物に足す。もう結んである人物(登場人物も)は何もしない。"""
    linked = {row.character_id for row in _links(s, plot_id)}
    s.add_all([PlotCharacter(plot_id=plot_id, character_id=character_id, mentioned=True)
               for character_id in dict.fromkeys(character_ids) if character_id not in linked])
    s.flush()


def remove_characters(s: Session, plot_id: int, character_ids: list[int], mentioned: bool) -> None:
    """登場人物(`mentioned` が真なら名前だけ出る人物)から外す。結んでいない人物は飛ばす。"""
    for row in _links(s, plot_id):
        if row.mentioned == mentioned and row.character_id in character_ids:
            s.delete(row)
    s.flush()


def set_cast(s: Session, plot_id: int, character_ids: list[int] | None, mentioned_character_ids: list[int] | None) -> None:
    """登場人物と名前だけ出る人物を、渡した方だけ置き換える(渡さなかった方は今のまま。名前だけ出る人物からは、登場人物にもいる人物を
    除く)。残る人物の行は使い回し(登場人物と名前だけ出る人物のあいだを移っても作り直さない)、外れた人物の行だけを消す。"""
    rows = _links(s, plot_id)
    cast = list(dict.fromkeys(character_ids if character_ids is not None
                              else [row.character_id for row in rows if not row.mentioned]))
    mentions = [character_id for character_id in dict.fromkeys(
        mentioned_character_ids if mentioned_character_ids is not None
        else [row.character_id for row in rows if row.mentioned]) if character_id not in cast]
    wanted = {**{character_id: False for character_id in cast}, **{character_id: True for character_id in mentions}}
    for row in rows:
        if row.character_id in wanted:
            row.mentioned = wanted.pop(row.character_id)
        else:
            s.delete(row)
    s.add_all([PlotCharacter(plot_id=plot_id, character_id=character_id, mentioned=mentioned)
               for character_id, mentioned in wanted.items()])
    s.flush()


def _group_links(s: Session, plot_id: int) -> list[PlotSocialGroup]:
    return list(s.scalars(select(PlotSocialGroup).where(PlotSocialGroup.plot_id == plot_id)).all())


def add_social_groups(s: Session, plot_id: int, social_group_ids: list[int]) -> None:
    """プロットの筋で動く群れを足す。もう結んである群れは何もしない。"""
    linked = {row.social_group_id for row in _group_links(s, plot_id)}
    s.add_all([PlotSocialGroup(plot_id=plot_id, social_group_id=group_id)
               for group_id in dict.fromkeys(social_group_ids) if group_id not in linked])
    s.flush()


def remove_social_groups(s: Session, plot_id: int, social_group_ids: list[int]) -> None:
    """プロットの筋で動く群れから外す。結んでいない群れは飛ばす。"""
    for row in _group_links(s, plot_id):
        if row.social_group_id in social_group_ids:
            s.delete(row)
    s.flush()


def set_social_groups(s: Session, plot_id: int, social_group_ids: list[int]) -> None:
    """プロットの筋で動く群れを置き換える。残る群れの行には触れない。"""
    remove_social_groups(s, plot_id, [row.social_group_id for row in _group_links(s, plot_id)
                                      if row.social_group_id not in social_group_ids])
    add_social_groups(s, plot_id, social_group_ids)
