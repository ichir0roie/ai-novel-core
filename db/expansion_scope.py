#!/usr/bin/env python3
"""書き込みの文脈に立てた展開(`expansion`)の id。立っているあいだに足した出来事に、`db/expansion_link.py` がその展開を結ぶ。

web のセッションは段・入口を API で回すので、同じ値をヘッダ(`EXPANSION_HEADER`)で運び、API の側で `expanding` に戻す。
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar

_expansion_id: ContextVar[int | None] = ContextVar("expansion_id", default=None)

EXPANSION_HEADER = "x-novel-expansion"


def current() -> int | None:
    return _expansion_id.get()


@contextmanager
def expanding(expansion_id: int | None) -> Iterator[int | None]:
    """展開を立てる。この中で足した出来事に、その展開が結ばれる。"""
    token = _expansion_id.set(expansion_id)
    try:
        yield expansion_id
    finally:
        _expansion_id.reset(token)


def headers() -> dict[str, str]:
    """API に運ぶヘッダ。展開が立っていなければ送らない。"""
    expansion_id = current()
    return {} if expansion_id is None else {EXPANSION_HEADER: str(expansion_id)}


def from_headers(given: Mapping[str, str], fixed_user: bool = False) -> int | None:
    """API が受けたヘッダから展開の id を戻す。`fixed_user`(画面の鍵)なら、ヘッダに関わらず展開を立てない。"""
    if fixed_user:
        return None
    expansion = given.get(EXPANSION_HEADER)
    return int(expansion) if expansion else None
