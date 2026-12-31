"""確定した本文から書いた差分を、db に入れるまで手元のファイルに持つ。

相手は名前で受けて id に直すので、登場人物を `stage` で写しておく。
語り部が `stage` を打ち直すと、置き場は空からになる(前の回の差分が残ると、次に入れるときに混ざる)。
人物役も一人ずつ起こすコマンドなので、pydantic・sqlalchemy は `close` の中でだけ読み込む(読み込むだけで一回に 0.3〜0.5 秒かかる)。
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2] / ".cache" / "episode_session"
# 形を変えたら上げる。形の違う古いファイルは読まずに断る(`stage` で作り直せるので、読み替えない)
VERSION = 4

OUTCOME_KEYS = {"histories", "met", "ties", "worn", "removed", "appearance", "moved_to", "learned", "habits", "motivations", "stale"}
# `basis` は、行の根拠にした本文の一節。本文と突き合わせながら書かせるために書かせ、差分には残さない
HISTORY_KEYS = {"text", "basis"}
MET_KEYS = {"name", "relation", "history", "basis"}
TIE_KEYS = {"name", "history", "basis"}
WORN_KEYS = {"name", "description", "basis"}
STALE_KEYS = {"line", "why", "rest"}
HABIT_KEYS = {"situation", "partner", "text", "replaces"}
MOTIVATION_KEYS = {"id", "strength", "text"}


@dataclass
class SessionState:
    # 登場人物の id と名前。`stage` で写す
    cast: dict[int, str] = field(default_factory=dict)
    # 差分を db に入れ終えたか。`stage` を打ち直せば戻る
    applied: bool = False


class SessionStore:
    def __init__(self, episode_id: int):
        self.episode_id = episode_id
        self.dir = ROOT / f"e{episode_id}"

    @property
    def _session_path(self) -> Path:
        return self.dir / "session.json"

    def _outcome_path(self, character_id: int) -> Path:
        return self.dir / "outcomes" / f"{character_id}.json"

    def load(self) -> SessionState:
        value = json.loads(self._session_path.read_text(encoding="utf-8")) if self._session_path.exists() else {}
        if value.get("version") != VERSION:
            raise ValueError(f"話 id={self.episode_id} の登場人物を写していない。先に stage --episode {self.episode_id} を打つ")
        return SessionState(cast={int(key): name for key, name in value["cast"].items()}, applied=value["applied"])

    def _save(self, session: SessionState) -> None:
        _write(self._session_path, {"version": VERSION, **asdict(session)})

    def start(self, cast: dict[int, str]) -> None:
        """登場人物を写し、前の回の差分を消す。"""
        for path in (self.dir / "outcomes").glob("*.json"):
            path.unlink()
        self._save(SessionState(cast=cast))

    def close(self, character_id: int, value: dict[str, Any]) -> dict[str, Any]:
        """登場人物一人の差分を、確定した本文から書く(`data_access_logic/episode/outcomes.py` の `CharacterOutcome` の形)。
        知り合った相手と、すでに関係のある相手(`ties`)は名前で受け、登場人物の id に直す。モチベーションの増減(`motivations`)は、本人の行の id(新しい思いは null)・
        強さ(果たした・消えたなら 0)・内容(強さが変わっただけなら null)で受け、人物モードの増減(`MotivationChange`)の形に直す。
        身についた癖(`habits`)は、相手を名前(限らなければ null)・変わった前の癖を癖id で受け、癖の増減(`NuanceChangeDraft`)の形に直す。
        この話で嘘になった前からの行(`stale`)は、行の頭の文で受ける。根拠にした本文の一節(`basis`)と、嘘になったわけ(`why`)は残さない。
        直した形を確かめてから書くので、崩れはdb に入れる前に分かる。書き直せば置き換わる。"""
        # ほかのコマンドを軽く保つため、ここでだけ読む(モジュールの頭の docstring)
        from pydantic import ValidationError

        from data_access_logic.character.record import MotivationChange
        from data_access_logic.episode.outcomes import CharacterOutcome
        from db.schema import NuanceKind
        session = self.load()
        if character_id not in session.cast:
            raise ValueError(f"人物 id={character_id} は話 id={self.episode_id} の登場人物でない")
        _check_keys(value, OUTCOME_KEYS, "差分")
        ids = {name: id_ for id_, name in session.cast.items()}

        def cast_id(name: Any, where: str) -> int:
            if name not in ids:
                raise ValueError(f"{where}「{name}」は登場人物でない。登場人物: {'・'.join(ids)}")
            return ids[name]

        histories = []
        for line in value.get("histories") or []:
            if isinstance(line, dict):
                _check_keys(line, HISTORY_KEYS, "histories の行")
                line = line.get("text")
            histories.append(line)
        worn = []
        for item in value.get("worn") or []:
            _check_keys(item, WORN_KEYS, "worn の物")
            worn.append({"name": item.get("name"), "description": item.get("description")})
        stale = []
        for line in value.get("stale") or []:
            _check_keys(line, STALE_KEYS, "stale の行")
            stale.append({"line": line.get("line"), "rest": line.get("rest") or ""})
        met = []
        for partner in value.get("met") or []:
            _check_keys(partner, MET_KEYS, "met の相手")
            met.append({"character_id": cast_id(partner.get("name"), "met の相手"), "relation": partner.get("relation"),
                        "history": partner.get("history")})
        ties = []
        for partner in value.get("ties") or []:
            _check_keys(partner, TIE_KEYS, "ties の相手")
            ties.append({"character_id": cast_id(partner.get("name"), "ties の相手"), "history": partner.get("history")})
        habits = []
        for habit in value.get("habits") or []:
            _check_keys(habit, HABIT_KEYS, "habits の行")
            partner = habit.get("partner")
            habits.append({"character_id": character_id, "kind": NuanceKind.HABIT.value, "situation": habit.get("situation") or "",
                           "target_character_id": None if partner is None else cast_id(partner, "habits の相手(限らない癖は null)"),
                           "text": habit.get("text") or "", "replaces_nuance_id": habit.get("replaces")})
        motivations = []
        for change in value.get("motivations") or []:
            _check_keys(change, MOTIVATION_KEYS, "motivations の行")
            motivations.append({"character_id": character_id, "motivation_id": change.get("id"),
                                "strength": change.get("strength"), "text": change.get("text")})
        outcome = {"character_id": character_id, "histories": histories, "met": met, "ties": ties, "worn": worn,
                   "nuance_changes": habits, "stale": stale,
                   **{key: value[key] for key in ("removed", "appearance", "moved_to", "learned") if key in value}}
        try:
            CharacterOutcome.model_validate(outcome)
            for change in motivations:
                MotivationChange.model_validate(change)
        except ValidationError as error:
            raise ValueError(f"差分の形が崩れている: {error}") from error
        outcome["motivations"] = motivations
        _write(self._outcome_path(character_id), outcome)
        return outcome

    def written(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """書いた差分(モチベーションの増減を除く)と、モチベーションの増減。登場人物の順。"""
        outcomes = [json.loads(path.read_text(encoding="utf-8"))
                    for character_id in self.load().cast if (path := self._outcome_path(character_id)).exists()]
        return ([{key: value for key, value in outcome.items() if key != "motivations"} for outcome in outcomes],
                [change for outcome in outcomes for change in outcome.get("motivations") or []])

    def mark_applied(self) -> None:
        session = self.load()
        session.applied = True
        self._save(session)


def _check_keys(value: dict[str, Any], allowed: set[str], where: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"{where} に知らない欄 {sorted(unknown)} がある。使えるのは {sorted(allowed)}")


def _write(path: Path, value: Any) -> None:
    """読む側が書きかけのファイルを読まないように、別のファイルに書いてから差し替える。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path)
