"""手元の転送が張り直すあいだ、繋ぐのを待つ(`db/schema.py` の `_connect_through_tunnel`)。"""
import pytest

from db import schema


class _DbError(Exception):
    pass


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(schema, "sleep", lambda seconds: None)


def _connect(*results: object):
    left = list(results)

    def connect() -> object:
        result = left.pop(0)
        if isinstance(result, Exception):
            raise result
        return result
    return connect


def test_waits_while_the_tunnel_refuses():
    connect = _connect(_DbError("Connection refused"), _DbError("Connection refused"), "接続")

    assert schema._connect_through_tunnel(connect, _DbError) == "接続"


def test_gives_up_when_the_tunnel_stays_down():
    with pytest.raises(_DbError, match="refused"):
        schema._connect_through_tunnel(_connect(_DbError("Connection refused")), _DbError, wait_seconds=0)


def test_other_failures_are_not_retried():
    with pytest.raises(_DbError, match="password"):
        schema._connect_through_tunnel(_connect(_DbError("password authentication failed"), "接続"), _DbError)
