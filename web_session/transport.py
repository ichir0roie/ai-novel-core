#!/usr/bin/env python3
"""web のセッションから画面(Amplify)の `/api/*` を合言葉付きで叩く。

db の表の定義(sqlalchemy)を読み込まないので、人物役のコマンド(`tool.episode_session`)のように何度も起こすものが
すぐ立ち上がる。段の型で受けるのは `web_session/api.py`。
"""
from __future__ import annotations

import os
import time
from typing import Any

import httpx

from db import expansion_scope, story_scope

# `gui/api/app.py` の `API_KEY_HEADER` と同じ名前
_API_KEY_HEADER = "x-novel-api-key"
# 段は db だけなので短いが、Lambda の立ち上がり(コンテナの冷えた起動)を待てるようにする
_TIMEOUT = 120.0

# 何も書かれなかったと分かる失敗を、やり直すまでに待つ秒数
_RETRY_WAITS = (1.0, 3.0)

# 続けて何度も呼ぶので、接続を使い回して TLS の握手を一度で済ませる
_client: httpx.Client | None = None


class ApiError(RuntimeError):
    pass


def _base_url() -> str:
    url = os.environ.get("NOVEL_API_URL", "").strip().rstrip("/")
    if not url:
        raise ApiError("NOVEL_API_URL(Amplify の URL)が無い。web の環境の環境変数に置く")
    return url


def _send(path: str, body: Any) -> httpx.Response:
    global _client
    if _client is None:
        _client = httpx.Client(timeout=_TIMEOUT)
    # 展開(`db/expansion_scope.py`)と作品(`db/story_scope.py`)は、流れの中で立てた値を API へ運ぶ
    return _client.post(f"{_base_url()}{path}", json=body,
                        headers={_API_KEY_HEADER: os.environ.get("NOVEL_API_KEY", ""), **expansion_scope.headers(),
                                 **story_scope.headers()})


def _rolled_back(response: httpx.Response) -> bool:
    """db が混み合って巻き戻ったという返り(`gui/api/app.py` の `_db_busy`)か。Lambda などが返す 503 は、書き終えたかが分からない。"""
    return response.status_code == 503 and "db is busy" in response.text


def post(path: str, body: Any) -> Any:
    """繋がらなかったときと、db が混み合って巻き戻ったときだけやり直す。送ったあとに切れたときは、書き込みが二重になりうるので
    やり直さない。"""
    for wait in _RETRY_WAITS:
        try:
            response = _send(path, body)
        except httpx.ConnectError, httpx.ConnectTimeout:
            time.sleep(wait)
            continue
        if not _rolled_back(response):
            break
        time.sleep(wait)
    else:
        response = _send(path, body)
    if response.is_error:
        raise ApiError(f"{path} が {response.status_code} を返した: {response.text[-2000:]}")
    return response.json()


def run_entrance(entrance_id: str, args: dict[str, Any]) -> Any:
    """db だけの入口(`data_access_logic` の入口のうち claude を叩かないもの)を API で呼び、結果の JSON を返す。"""
    return post(f"/api/interface/{entrance_id}", {"args": args})["result"]
