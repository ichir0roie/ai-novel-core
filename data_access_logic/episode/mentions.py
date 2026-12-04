#!/usr/bin/env python3
"""話に名前だけ出る人物(`episode_character.mentioned`)。

登場人物も名前だけ出る人物も、本文を書く前に Claude がプロットから決めて `CastEpisode` で結ぶ。
本文・プロットの字面からは拾わない(同じ名の別人・語の途中の一致を拾うので)。確定のあとも結び直さない。
"""
from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.orm import Session

from db.schema import Character, Episode, EpisodeCharacter


def cast_characters(episode: Episode) -> list[Character]:
    """`episode_characters` と `EpisodeCharacter.character` を読んだ話から。"""
    return [link.character for link in episode.episode_characters if not link.mentioned]


def mentioned_in(episode: Episode) -> list[Character]:
    """`episode_characters` と `EpisodeCharacter.character` を読んだ話から。"""
    return [link.character for link in episode.episode_characters if link.mentioned]


def set_mentions(s: Session, episode_id: int, character_ids: list[int], cast_ids: list[int]) -> None:
    """名前だけ出る人物の行を置き換える。登場人物にもいる人物は除く。"""
    s.execute(delete(EpisodeCharacter).where(EpisodeCharacter.episode_id == episode_id, EpisodeCharacter.mentioned))
    s.add_all([EpisodeCharacter(episode_id=episode_id, character_id=character_id, mentioned=True)
               for character_id in dict.fromkeys(character_ids) if character_id not in cast_ids])
    s.flush()
