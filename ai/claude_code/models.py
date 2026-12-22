#!/usr/bin/env python3
"""`claude -p` に渡すモデルと effort。環境変数(`.env` でよい)で差し替え、無い・空のものは下の既定にする。"""
from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import NamedTuple


class ModelChoice(NamedTuple):
    model: str
    effort: str


BASE = ModelChoice("claude-opus-5-6", "high")
# 人物の目の段(一時間ごとの手・居合わせた相手への応じなど)。数が多いので effort を下げる。
# 一番安いモデル(haiku)では、相手の一人称・口調が移った
CHARACTER = ModelChoice("claude-opus-5-6", "medium")


@cache
def load_env() -> None:
    """`.env` の `DEM_CLAUDE_AI_*` を環境変数に読む。claude を叩く前に一度だけ。import のときには読まない
    (API の Lambda は claude を叩かず、dotenv の import がコールドスタートを延ばすため)"""
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def base() -> ModelChoice:
    return _choice("DEM_CLAUDE_AI", BASE)


def character() -> ModelChoice:
    return _choice("DEM_CLAUDE_AI_CHARACTER", CHARACTER)


def _choice(prefix: str, default: ModelChoice) -> ModelChoice:
    load_env()
    return ModelChoice(os.environ.get(f"{prefix}_MODEL") or default.model,
                       os.environ.get(f"{prefix}_EFFORT") or default.effort)
