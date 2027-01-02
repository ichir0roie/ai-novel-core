"""なろうへの投稿の結び(`tool/narou.py`)。画面は偽物に差し替え、なろうには繋がない。"""
from contextlib import contextmanager
from datetime import datetime
from types import SimpleNamespace

import pytest

pytest.importorskip("playwright")

from db.schema import Episode, NarouPart, Story, get_env_session  # noqa: E402
from sqlalchemy import func, select  # noqa: E402
from tool import narou  # noqa: E402


class _Narou:
    """なろうの小説一つの、部分の一覧。"""

    def __init__(self, first_id: int):
        self.parts = [narou.Listed(id=first_id, title="前の話")]
        self.posts = 0
        self.fail_after_post = False

    def add(self, title: str) -> int:
        self.parts.append(narou.Listed(id=self.parts[-1].id + 1, title=title))
        return self.parts[-1].id


@pytest.fixture
def site(world, tmp_path, monkeypatch: pytest.MonkeyPatch) -> _Narou:
    with get_env_session() as s, s.begin():
        s.get_one(Story, world.story_id).narou_novel_id = 2_000_000_000 + world.story_id
        last = s.scalar(select(func.max(NarouPart.novel_data_id))) or 0
    fake = _Narou(last + 1000)

    @contextmanager
    def open_site(_headed: bool):
        yield SimpleNamespace(page=SimpleNamespace(screenshot=lambda **_: None, url="updateend"), click=lambda _: None)

    def post_draft(_site) -> None:
        fake.posts += 1
        fake.add("テスト第一話")
        _edit(world.episode_id, "投稿のあいだに直した本文")
        if fake.fail_after_post:
            raise SystemExit("投稿の終わりの窓が思っていた形でない")

    monkeypatch.setattr(narou, "STATE_DIR", tmp_path)
    monkeypatch.setattr(narou, "open_site", open_site)
    monkeypatch.setattr(narou, "fill_form", lambda _site, _post: None)
    monkeypatch.setattr(narou, "novel_parts", lambda _site, _novel_id: list(fake.parts))
    monkeypatch.setattr(narou, "post_draft", post_draft)
    return fake


def _edit(episode_id: int, text: str) -> None:
    with get_env_session() as s, s.begin():
        s.get_one(Episode, episode_id).main_text = text


def _posted(episode_id: int) -> tuple[int, datetime, datetime] | None:
    with get_env_session() as s:
        part = narou.part_of(s, episode_id)
        return None if part is None else (part.novel_data_id, part.posted_at, s.get_one(Episode, episode_id).updated_at)


def _post(episode_id: int) -> None:
    narou.post_episode(episode_id, submit=True, force=False, headed=False)


def test_text_edited_while_posting_is_outdated(world, site):
    _post(world.episode_id)

    posted = _posted(world.episode_id)
    assert posted is not None and posted[0] == site.parts[-1].id and posted[1] < posted[2]
    assert world.episode_id in [row["id"] for row in narou.outdated_episodes()]
    assert narou.read_posting(world.episode_id) is None


def test_posting_again_after_a_failure_links_instead_of_posting_twice(world, site):
    site.fail_after_post = True
    with pytest.raises(SystemExit):
        _post(world.episode_id)
    assert _posted(world.episode_id) is None

    _post(world.episode_id)

    posted = _posted(world.episode_id)
    assert site.posts == 1 and posted is not None and posted[0] == site.parts[-1].id
    # 結んだのは前の回に載せた本文なので、そのあとの直しはまだ載っていない
    assert posted[1] < posted[2]


def test_posting_again_stops_when_the_added_part_has_another_title(world, site, monkeypatch):
    monkeypatch.setattr(narou, "post_draft", lambda _site: (_ for _ in ()).throw(SystemExit("落ちた")))
    with pytest.raises(SystemExit, match="落ちた"):
        _post(world.episode_id)
    site.add("知らない題")

    with pytest.raises(SystemExit, match="知らない題"):
        _post(world.episode_id)
    # 手で結べば、印は消える
    narou.save_posted(world.episode_id, site.parts[-1].id)
    assert narou.read_posting(world.episode_id) is None
