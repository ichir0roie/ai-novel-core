"""ローカル版の `.env`(`db/local_env.py`)が、どの URL を残し、どれを差し替えるか。"""
import os
from pathlib import Path

import pytest

from db import local_env

LOCAL = "postgresql+psycopg://novel:novel@127.0.0.1:55432/novel"
RDS = "postgresql+psycopg://novel_app@127.0.0.1:15432/novel?sslmode=require"


@pytest.fixture
def env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / ".env"
    monkeypatch.setattr(local_env, "ENV_FILE", path)
    # monkeypatch に元の値を覚えさせ、`load` が書いた値もテストのあとに戻す
    for name in ("DEM_DATABASE_URL", "DEM_DATABASE_IAM_AUTH", "DEM_EMBED_MODEL"):
        monkeypatch.setenv(name, "")
    return path


def test_local_url_is_used_when_nothing_is_given(env_file: Path):
    env_file.write_text(f"DEM_DATABASE_URL={LOCAL}\nDEM_EMBED_MODEL=none\n", encoding="utf-8")
    local_env.load()
    assert (os.environ["DEM_DATABASE_URL"], os.environ["DEM_EMBED_MODEL"]) == (LOCAL, "none")


def test_rds_url_from_vscode_is_replaced(env_file: Path, monkeypatch: pytest.MonkeyPatch):
    env_file.write_text(f"DEM_DATABASE_URL={LOCAL}\n", encoding="utf-8")
    monkeypatch.setenv("DEM_DATABASE_URL", RDS)
    monkeypatch.setenv("DEM_DATABASE_IAM_AUTH", "1")
    local_env.load()
    assert os.environ["DEM_DATABASE_URL"] == LOCAL
    assert "DEM_DATABASE_IAM_AUTH" not in os.environ


def test_explicit_url_without_iam_is_kept(env_file: Path, monkeypatch: pytest.MonkeyPatch):
    """テスト用の db に固定したあとで読んでも、本番の db に戻さない。"""
    env_file.write_text(f"DEM_DATABASE_URL={LOCAL}\n", encoding="utf-8")
    monkeypatch.setenv("DEM_DATABASE_URL", LOCAL + "_test")
    local_env.load()
    assert os.environ["DEM_DATABASE_URL"] == LOCAL + "_test"


def test_env_file_without_url_changes_nothing(env_file: Path, monkeypatch: pytest.MonkeyPatch):
    env_file.write_text("DEM_CLAUDE_AI_MODEL=x\n", encoding="utf-8")
    monkeypatch.setenv("DEM_DATABASE_URL", RDS)
    monkeypatch.setenv("DEM_DATABASE_IAM_AUTH", "1")
    local_env.load()
    assert (os.environ["DEM_DATABASE_URL"], os.environ["DEM_DATABASE_IAM_AUTH"]) == (RDS, "1")
    assert local_env.database_url() is None
