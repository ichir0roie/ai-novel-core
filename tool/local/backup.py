#!/usr/bin/env python3
"""ローカル版の db を `backup/` に書き出す(`.docs/local.md` の「バックアップ」)。リポジトリのルートから:

    .venv/bin/python -m tool.local.backup
"""
from __future__ import annotations

import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from data_access_logic.logs import configure_logging
from db import local_env
from tool.local.setup import is_container

logger = logging.getLogger("tool.local.backup")


def dump() -> Path:
    url = local_env.database_url()
    if url is None:
        sys.exit(".env に NOVEL_MODE=local と DEM_DATABASE_URL が無い(ローカル版ではない)")
    parsed = make_url(url)
    if is_container(url):
        command = ["docker", "exec", "novel-postgis", "pg_dump", "-U", parsed.username or "", "-Fc", parsed.database or ""]
    else:
        command = ["pg_dump", "-Fc", parsed.set(drivername="postgresql").render_as_string(hide_password=False)]
    path = local_env.ENV_FILE.parent / "backup" / f"novel-{datetime.now():%Y%m%d-%H%M%S}.dump"
    path.parent.mkdir(exist_ok=True)
    try:
        with path.open("wb") as file:
            subprocess.run(command, stdout=file, check=True)
    except (OSError, subprocess.CalledProcessError):
        # 途中で切れたファイルを、使えるバックアップと取り違えないようにする
        path.unlink(missing_ok=True)
        raise
    logger.info(f"書き出した: {path}")
    return path


if __name__ == "__main__":
    configure_logging()
    dump()
