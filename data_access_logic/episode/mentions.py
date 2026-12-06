#!/usr/bin/env python3
"""話の登場人物と名前だけ出る人物。どちらも話のプロット(`plot_character`)が持つ(`data_access_logic/plot/cast.py`)。"""
from __future__ import annotations

from data_access_logic.plot import cast
from db.schema import Character, Episode


def cast_characters(episode: Episode) -> list[Character]:
    """`material.load_episode` で読んだ話から。"""
    return cast.cast_characters(episode.plot)


def mentioned_in(episode: Episode) -> list[Character]:
    """`material.load_episode` で読んだ話から。"""
    return cast.mentioned_in(episode.plot)
