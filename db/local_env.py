#!/usr/bin/env python3
"""ローカル版の設定(リポジトリのルートの `.env`)を環境変数に読む。

`.env` に `DEM_DATABASE_URL` があれば、AWS を使わず手元の PostgreSQL を本番の db とするローカル版(`.docs/local.md`)。
無ければ何もしない。`db.schema` は import した時に db を固定するので、その前に読む。
"""
from __future__ import annotations

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def database_url() -> str | None:
    """`.env` に書いた、ローカル版の db の URL。ローカル版でなければ None。"""
    return _values().get("DEM_DATABASE_URL")


def load() -> None:
    values = _values()
    if "DEM_DATABASE_URL" not in values:
        return
    # `.vscode` は RDS への URL を IAM 認証で渡してくる。ローカル版に RDS は無いので `.env` の方を使う。
    # IAM 認証でない URL(テスト用の db・手で渡したもの)は、渡された方を残す
    if os.environ.get("DEM_DATABASE_IAM_AUTH") == "1":
        del os.environ["DEM_DATABASE_IAM_AUTH"]
        os.environ.pop("DEM_DATABASE_URL", None)
    for name, value in values.items():
        if not os.environ.get(name):
            os.environ[name] = value


def _values() -> dict[str, str]:
    if not ENV_FILE.is_file():
        return {}
    # API の Lambda には `.env` が無い。dotenv の import でコールドスタートを延ばさないよう、在るときだけ読む
    from dotenv import dotenv_values

    return {name: value for name, value in dotenv_values(ENV_FILE, encoding="utf-8").items() if value}
