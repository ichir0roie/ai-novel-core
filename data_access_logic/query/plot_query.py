#!/usr/bin/env python3
from __future__ import annotations

from collections.abc import Collection

from sqlalchemy import ColumnElement, ScalarSelect, Select, select, true

from db.schema import Embedding, Plot


def has_text() -> ColumnElement[bool]:
    return Plot.text.regexp_match(r"\S")


def plot_vector(plot_id: int, model: str) -> ScalarSelect[list[float]]:
    return select(Embedding.embedding).where(Embedding.plot_id == plot_id, Embedding.model == model).scalar_subquery()


def plots_by_vector_select(vector: list[float] | ScalarSelect[list[float]], model: str,
                           story_ids: Collection[int] | None = None) -> Select[Plot, float]:
    """`(プロット, コサイン類似度)` を、近い順に。`story_ids` を渡すと、その作品のプロットに絞る。
    文を消したプロットには前の文の埋め込みが残るので、文のあるプロットだけにする。"""
    distance = Embedding.embedding.cosine_distance(vector)
    return (select(Plot, 1 - distance)
            .join(Embedding, Embedding.plot_id == Plot.id)
            .where(Embedding.model == model, has_text(),
                   true() if story_ids is None else Plot.story_id.in_(list(story_ids)))
            .order_by(distance, Plot.id))
