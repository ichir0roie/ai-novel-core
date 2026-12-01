#!/usr/bin/env python3
"""話の本文の履歴。`Episode.main_text` が変わる flush のたびに、直す前の本文を `episode_text_history` に足す。

GUI の保存・Claude の入口・web のセッションの API の段は、どれも ORM の行を直して flush するので、入口ごとに書かなくても
ここを必ず通る。`update(Episode)` の一括の書き込みは flush を通らないので、本文をその形で直さない。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import event
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from db.schema import Episode, EpisodeTextHistory


def _before_flush(s: Session, _context: Any, _instances: Any) -> None:
    for row in list(s.dirty):
        if not isinstance(row, Episode):
            continue
        history = sa_inspect(row).attrs.main_text.history
        if not history.has_changes():
            continue
        before = history.deleted[0] if history.deleted else None
        # 空の本文(枠だけの話)は残すものが無い。同じ文を入れ直しただけのときも残さない
        if not before or before == row.main_text:
            continue
        s.add(EpisodeTextHistory(episode_id=row.id, main_text=before))


def install() -> None:
    event.listen(Session, "before_flush", _before_flush)
