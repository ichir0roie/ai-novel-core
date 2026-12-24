#!/usr/bin/env python3
"""ローカル版(AWS を使わず、手元の PostgreSQL を本番の db とする。`.docs/local.md`)を用意する。リポジトリのルートから:

    .venv/bin/python -m tool.local.setup

何度走らせてもよい。サーバー(Docker)と db `novel` が無ければ作り、`.env` に向け先を書く。
コードを更新したあとに回せば、バックアップを取ってからマイグレーションを当てる。
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys

from data_access_logic.logs import configure_logging
from db import local_env

logger = logging.getLogger("tool.local.setup")

DATABASE_NAME = "novel"


def main() -> None:
    configure_logging()
    # alembic は import するだけで部品の一覧を INFO に並べる
    logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)
    url = local_env.database_url()
    # 自分で用意したサーバーを `.env` に書いていれば、Docker は使わない
    if url is None or is_container(url):
        url = _start_container()
    if local_env.database_url() is None:
        _write_env(url)
    # 渡されている URL(RDS など)に当てないよう、ここから先はローカル版の db に固定する
    os.environ["DEM_DATABASE_URL"] = url
    os.environ.pop("DEM_DATABASE_IAM_AUTH", None)
    _upgrade()
    logger.info("用意できた。画面は `.venv/bin/python -m gui.dev` で開く")


def is_container(url: str) -> bool:
    """`infra_local/postgis.sh` が動かすサーバーか。"""
    from sqlalchemy.engine import make_url

    parsed = make_url(url)
    return parsed.host == "127.0.0.1" and parsed.port == 55432


def _start_container() -> str:
    root = local_env.ENV_FILE.parent
    result = subprocess.run(["bash", "infra_local/postgis.sh", sys.executable, DATABASE_NAME], cwd=root,
                            stdout=subprocess.PIPE, text=True, encoding="utf-8")
    if result.returncode:
        sys.exit("手元の PostgreSQL を用意できなかった。Docker が起きているか確かめる")
    return result.stdout.strip().splitlines()[-1]


def _write_env(url: str) -> None:
    path = local_env.ENV_FILE
    before = path.read_text(encoding="utf-8") if path.exists() else ""
    if before and not before.endswith("\n"):
        before += "\n"
    path.write_text(f"{before}# ローカル版(.docs/local.md)\nDEM_DATABASE_URL={url}\nDEM_EMBED_MODEL=none\n", encoding="utf-8")
    logger.info(f"{path} に向け先を書いた")


def _upgrade() -> None:
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import text

    from db.postgres.init_db import ALEMBIC_INI
    from db.schema import engine
    from tool.local import backup

    config = Config(str(ALEMBIC_INI))
    with engine.connect() as conn:
        current = conn.scalar(text("SELECT version_num FROM alembic_version"))
    if current == ScriptDirectory.from_config(config).get_current_head():
        return
    logger.info("db の形が古いので、バックアップを取ってからマイグレーションを当てる")
    backup.dump()
    command.upgrade(config, "head")


if __name__ == "__main__":
    main()
