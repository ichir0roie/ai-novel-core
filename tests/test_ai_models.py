"""`claude -p` に渡すモデルと effort(`ai/claude_code/models.py`)。"""
from __future__ import annotations

from unittest import mock

import pytest
from pydantic import BaseModel

from ai.claude_code import ai_client, models

_generate = ai_client.generate

_NAMES = ["DEM_CLAUDE_AI_MODEL", "DEM_CLAUDE_AI_EFFORT", "DEM_CLAUDE_AI_CHARACTER_MODEL", "DEM_CLAUDE_AI_CHARACTER_EFFORT"]


class _Answer(BaseModel):
    answer: str


@pytest.fixture(autouse=True)
def _no_env(monkeypatch):
    models.load_env()
    for name in _NAMES:
        monkeypatch.delenv(name, raising=False)


def _passed(**kwargs) -> tuple[str, str]:
    reply = ai_client._Reply(subtype="success", structured_output={"answer": "はい"})
    with mock.patch.object(ai_client, "_reply", return_value=reply) as replied:
        _generate("問い", _Answer, style_scope=None, **kwargs)
    args = replied.call_args.args[1]
    return args[args.index("--model") + 1], args[args.index("--effort") + 1]


@pytest.mark.parametrize("value", [None, ""])
def test_defaults_without_env(monkeypatch, value):
    if value is not None:
        for name in _NAMES:
            monkeypatch.setenv(name, value)
    assert models.base() == ("claude-opus-5-6", "high")
    assert models.character() == ("claude-opus-5-6", "medium")
    assert _passed() == models.BASE


def test_env_overrides_each_value(monkeypatch):
    monkeypatch.setenv("DEM_CLAUDE_AI_MODEL", "claude-opus-5-5")
    monkeypatch.setenv("DEM_CLAUDE_AI_CHARACTER_EFFORT", "low")
    assert _passed() == ("claude-opus-5-5", "high")
    assert models.character() == ("claude-opus-5-6", "low")
    assert _passed(model="sonnet", effort="max") == ("sonnet", "max")
