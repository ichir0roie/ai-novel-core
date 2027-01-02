"""本人の来歴を、上限を越えたときだけ省く(`data_access_logic/character/knowledge.py`)。"""
from data_access_logic.character import knowledge
from data_access_logic.character.knowledge import KnownHistory
from db.stamp import Stamp


def _history(year: int, text: str = "", kind: str | None = None) -> KnownHistory:
    return KnownHistory(start=Stamp.parse(str(year)), kind=kind, description=text.ljust(100, "。"))


def test_short_histories_are_kept_as_they_are():
    histories = [_history(1000 + i) for i in range(10)]
    assert knowledge._trimmed_histories(histories, lambda _: False) == (histories, 0)


def test_long_histories_keep_ongoing_recent_and_related_rows(monkeypatch):
    monkeypatch.setattr(knowledge, "_HISTORY_LETTERS", 1000)
    monkeypatch.setattr(knowledge, "_RECENT_HISTORY_LETTERS", 500)
    held, related = _history(1000, "指輪", "持ち物"), _history(1001, "カイと会った")
    histories = [held, related, *(_history(1100 + i) for i in range(20))]

    kept, omitted = knowledge._trimmed_histories(histories, knowledge._about(["カイ・テスト", "ノ"]))

    assert (len(kept), omitted) == (10, 12)
    assert kept[:2] == [held, related]
    assert kept[2:] == histories[-8:]
