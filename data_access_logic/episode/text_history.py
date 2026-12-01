#!/usr/bin/env python3
"""話の本文の履歴(`episode_text_history`)を読む。履歴の行は、置き換えられた古い本文と、置き換えた時刻(`created_at`)。"""
from __future__ import annotations

import difflib
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.material import Material
from data_access_logic.query import common_query
from db.schema import Episode, EpisodeTextHistory


class EpisodeTextVersion(Material):
    id: int
    # この本文が置き換えられた時刻
    created_at: datetime
    # 直す前の本文
    main_text: str


class EpisodeTextChange(BaseModel):
    # 直す前の本文を持つ履歴の行
    history_id: int
    changed_at: datetime
    # 直す前(`---`)から直した後(`+++`)への unified diff。行は本文の改行で区切る
    diff: str


def recent_versions(s: Session, episode_id: int, version_count: int) -> list[EpisodeTextVersion]:
    """新しい順に `version_count` 件。"""
    common_query.get_row(s, Episode, episode_id)
    rows = s.scalars(select(EpisodeTextHistory).where(EpisodeTextHistory.episode_id == episode_id)
                     .order_by(EpisodeTextHistory.id.desc()).limit(version_count)).all()
    return [EpisodeTextVersion.model_validate(row) for row in rows]


def recent_changes(s: Session, episode_id: int, change_count: int, context_lines: int) -> list[EpisodeTextChange]:
    """新しい順に `change_count` 回の直しの差分。一番新しい直しの後は今の本文、それより前は一つ新しい履歴の本文と比べる。"""
    current = common_query.get_row(s, Episode, episode_id).main_text
    versions = recent_versions(s, episode_id, change_count)
    afters = [current, *(version.main_text for version in versions)]
    return [
        EpisodeTextChange(
            history_id=version.id, changed_at=version.created_at,
            diff="\n".join(difflib.unified_diff(
                version.main_text.splitlines(), after.splitlines(),
                fromfile="before", tofile="after", n=context_lines, lineterm="")))
        for version, after in zip(versions, afters)
    ]
