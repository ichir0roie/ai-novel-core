#!/usr/bin/env python3
"""動作モード。リポジトリのルートの `.env` に `NOVEL_MODE=local` があれば、AWS を使わず手元の PostgreSQL を本番の db とする
ローカル版(`.docs/local.md`)。無ければ AWS 版で、ここは何も変えない。

`db.schema` は import した時に db を固定するので、その前に `load` で `.env` の `DEM_DATABASE_URL` を環境変数に入れる。
"""
from __future__ import annotations

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def is_local() -> bool:
    return _values().get("NOVEL_MODE") == "local"


def database_url() -> str | None:
    """ローカル版の db の URL。AWS 版か、まだ用意していなければ None。"""
    return _values().get("DEM_DATABASE_URL") if is_local() else None


def load() -> None:
    if not is_local():
        return
    # `.vscode` は RDS への URL を IAM 認証で渡してくる。ローカル版に RDS は無いので捨てる。
    # IAM 認証でない URL(テスト用の db・手で渡したもの)は、渡された方を残す
    if os.environ.get("DEM_DATABASE_IAM_AUTH") == "1":
        del os.environ["DEM_DATABASE_IAM_AUTH"]
        os.environ.pop("DEM_DATABASE_URL", None)
    url = database_url()
    if url and not os.environ.get("DEM_DATABASE_URL"):
        os.environ["DEM_DATABASE_URL"] = url


def _values() -> dict[str, str]:
    if not ENV_FILE.is_file():
        return {}
    # API の Lambda には `.env` が無い。dotenv の import でコールドスタートを延ばさないよう、在るときだけ読む
    from dotenv import dotenv_values

    return {name: value for name, value in dotenv_values(ENV_FILE, encoding="utf-8").items() if value}
