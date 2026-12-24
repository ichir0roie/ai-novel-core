"""テスト用の道具。この下のモジュールは必ず、手元の PostGIS のテスト用の db(`novel_test`)を読み書きする。

`db.schema` は import 時に `DEM_DATABASE_URL` で engine を固定するので、この package の読み込み(= 配下のモジュールより先に走る)で
環境変数を差し替える。差し替える前の `DEM_DATABASE_URL`(手元は転送越しの RDS)は、本番を写すときの写し元として取っておく。
"""
import logging
import os
import subprocess
import sys

from sqlalchemy.engine import make_url

from db import local_env
from db.postgres.init_db import ALEMBIC_INI, admin_engine, database_exists

logger = logging.getLogger(__name__)

TEST_DATABASE_NAME = "novel_test"
# ローカル版(`.docs/local.md`)の本番は `.env` に書いた手元の db
local_env.load()
PRODUCTION_DATABASE_URL = os.environ.get("DEM_DATABASE_URL") or None
PRODUCTION_IAM_AUTH = os.environ.get("DEM_DATABASE_IAM_AUTH") == "1"


def _dev_database_url() -> str:
    """開発用の PostGIS の URL。渡されていなければ、テストで要ったこの時に `infra_local/postgis.sh` で用意する。"""
    dev = os.environ.get("DEM_DEV_DATABASE_URL")
    if dev:
        return dev
    logger.info("開発用の PostGIS を用意する(infra_local/postgis.sh)")
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    result = subprocess.run(["bash", os.path.join("infra_local", "postgis.sh"), sys.executable], cwd=root,
                            stdout=subprocess.PIPE, text=True, encoding="utf-8", check=True)
    dev = result.stdout.strip().splitlines()[-1]
    os.environ["DEM_DEV_DATABASE_URL"] = dev
    return dev


def _test_database_url() -> str:
    url = make_url(_dev_database_url()).set(database=TEST_DATABASE_NAME)
    production = make_url(PRODUCTION_DATABASE_URL) if PRODUCTION_DATABASE_URL else None
    # 取り違えて本番(転送越しの RDS も 127.0.0.1)に書かないよう、開発用の db と同じサーバーの別の db だけを許す。
    # ローカル版は本番も同じサーバーに置くので、db の名前が違えばよい
    local = PRODUCTION_DATABASE_URL == local_env.database_url()
    if url.host not in ("127.0.0.1", "localhost") or production and (production.host, production.port) == (url.host, url.port) \
            and not (local and production.database != url.database):
        raise RuntimeError(f"テスト用の db が手元の PostGIS を指していない: {url.render_as_string(hide_password=True)}")
    return url.render_as_string(hide_password=False)


TEST_DATABASE_URL = _test_database_url()

if "db.schema" in sys.modules and sys.modules["db.schema"].DATABASE_URL != TEST_DATABASE_URL:
    raise RuntimeError("db.schema がテスト用の db 以外で先に読み込まれている。tool.test 配下は "
                       f"{TEST_DATABASE_NAME} しか使わないので、こちらを先に import する")

os.environ["DEM_DATABASE_URL"] = TEST_DATABASE_URL
os.environ.pop("DEM_DATABASE_IAM_AUTH", None)


def ensure_test_db() -> None:
    """テスト用の db が無いか空なら、本番を写して作る。行があれば何もしない(作り直すのは `tool.test.recreate_db`)。"""
    if not _test_db_has_rows():
        copy_production_db()
        return
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import text

    from db.schema import engine

    with engine.connect() as conn:
        current = conn.scalar(text("SELECT version_num FROM alembic_version"))
    head = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()
    if current != head:
        logger.warning(f"テスト用の db のバージョン({current})がコードのバージョン({head})と違う。"
                       "`.venv/bin/python -m tool.test.recreate_db` で作り直す")


def _test_db_has_rows() -> bool:
    from sqlalchemy import inspect, text

    from db.schema import SEEDED_TABLES, Base, engine

    admin = admin_engine(make_url(TEST_DATABASE_URL))
    with admin.connect() as conn:
        exists = database_exists(conn, TEST_DATABASE_NAME)
    admin.dispose()
    if not exists:
        return False
    with engine.connect() as conn:
        names = set(inspect(conn).get_table_names())
        # init_db が入れるマスターの表は、写し終えたかの目安にならない
        return any(conn.scalar(text(f'SELECT 1 FROM "{table.name}" LIMIT 1'))
                   for table in Base.metadata.sorted_tables if table.name in names and table.name not in SEEDED_TABLES)


def copy_production_db() -> dict[str, int]:
    """テスト用の db を作り直し、本番の db の行を写す。写し元は読むだけ。表ごとの写した行数を返す。"""
    if not PRODUCTION_DATABASE_URL:
        raise RuntimeError("写し元の DEM_DATABASE_URL が無い。`tool.aws.rds --serve` の転送を張り、RDS への URL を渡しておく")
    from sqlalchemy import text

    from db.postgres import init_db
    from db.postgres.copy_db import copy_database
    from db.schema import engine, make_url_engine

    engine.dispose()
    admin = admin_engine(make_url(TEST_DATABASE_URL))
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DATABASE_NAME}" WITH (FORCE)'))
    admin.dispose()
    init_db.main(["--url", TEST_DATABASE_URL, "--create-database"])

    source = make_url_engine(PRODUCTION_DATABASE_URL, iam_auth=PRODUCTION_IAM_AUTH)
    try:
        return copy_database(source, engine)
    finally:
        source.dispose()
