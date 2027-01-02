"""db が混み合って巻き戻ったときと、繋がらなかったときだけやり直すか。"""
import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from data_access_logic import step
from web_session import transport


class _Busy(Exception):
    sqlstate = "40P01"


@pytest.fixture(autouse=True)
def no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(step, "_RETRY_WAITS", (0, 0))
    monkeypatch.setattr(transport, "_RETRY_WAITS", (0, 0))


def _failing(times: int, error: Exception):
    calls: list[int] = []

    def run(s: Session) -> int:
        calls.append(1)
        if len(calls) <= times:
            raise error
        return s.scalar(text("SELECT 1")) or 0

    return run, calls


def test_step_is_run_again_only_when_the_db_was_busy():
    busy = OperationalError("UPDATE", {}, _Busy())
    run, calls = _failing(2, busy)
    assert step.run(run) == 1 and len(calls) == 3

    run, calls = _failing(3, busy)
    with pytest.raises(OperationalError):
        step.run(run)
    assert len(calls) == 3

    for error in (OperationalError("UPDATE", {}, Exception("切れた")), ProgrammingError("UPDATE", {}, _Busy())):
        run, calls = _failing(1, error)
        with pytest.raises(type(error)):
            step.run(run)
        assert len(calls) == 1


@pytest.mark.parametrize(("first", "sent"), [
    (httpx.ConnectError("x"), 2), (httpx.Response(503, json={"detail": "db is busy; retry later"}), 2),
    # 送ったあとの失敗は、書き終えたかが分からない
    (httpx.ReadTimeout("x"), 1), (httpx.Response(503, text="Service Unavailable"), 1), (httpx.Response(500, text="x"), 1)])
def test_post_is_sent_again_only_when_nothing_was_written(monkeypatch: pytest.MonkeyPatch, first, sent):
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) > 1:
            return httpx.Response(200, json={"ok": True})
        if isinstance(first, Exception):
            raise first
        return first

    monkeypatch.setenv("NOVEL_API_URL", "http://test.invalid")
    monkeypatch.setattr(transport, "_client", httpx.Client(transport=httpx.MockTransport(handle)))
    if sent == 2:
        assert transport.post("/api/x", {}) == {"ok": True}
    else:
        with pytest.raises((transport.ApiError, httpx.ReadTimeout)):
            transport.post("/api/x", {})
    assert len(requests) == sent
