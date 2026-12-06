"""テストで話を足す。話の題・時刻・プロット・場所・登場人物は話のプロットが持つので、プロットを一緒に足して結ぶ。"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy.orm import Session

from db.schema import Episode, Plot, PlotCharacter


def episode_with_plot(s: Session, story_id: int, title: str, plot_text: str = "", location_id: int | None = None,
                      character_ids: Iterable[int] = (), mentioned_ids: Iterable[int] = (),
                      **episode_columns: Any) -> Episode:
    """`episode_columns` は話の列(`main_text`・`custom_stamp_id`・`viewpoint_character_id` など)。
    題・時刻(`start`・`end`)は話のプロットに書く。"""
    start, end = episode_columns.pop("start", None), episode_columns.pop("end", None)
    plot = Plot(story_id=story_id, name=title, text=plot_text, location_id=location_id, start=start, end=end,
                custom_stamp_id=episode_columns.get("custom_stamp_id"),
                plot_characters=[*(PlotCharacter(character_id=id_) for id_ in character_ids),
                                 *(PlotCharacter(character_id=id_, mentioned=True) for id_ in mentioned_ids)])
    s.add(plot)
    s.flush()
    episode = Episode(story_id=story_id, plot_id=plot.id, **episode_columns)
    s.add(episode)
    s.flush()
    return episode
