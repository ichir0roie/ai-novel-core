"""話のセッション(語り部と人物役の手番)の行を、db でなく手元のファイルに持つ。

掛け合いのあいだ手番を足す・読む・一手を入れるたびに API(Lambda・db)を往復すると、一手ごとに数秒かかった。
行は掛け合いのあいだだけ要るので、語り部と人物役が同じ機械で読み書きする `.cache` のファイルに置き、db には残さない。
掛け合いの前に読む材料(登場人物・知り合いと呼び名)は、語り部が `stage` で db から読んだときに写しておく。

手番は id の順に回る。一手の入っていない一番古い人物の行が、いま動く番。語りの行は手番に数えない。
同時に動く手番(`simultaneous`)は、すぐ前の手番と組になり、組のまだ動いていない行すべてに一度に番が開く。
人物役は自分の番に、前の自分の番から後の、自分が見聞きする語りとほかの人物の一手を、要求といっしょに受け取る。
番の行の時刻は、年を抜いた今の時刻(「いま」)と、前の自分の番からの隔たり(「前の番から」)にして渡す(`character/time_sense.py`)。
同じ組のほかの人物の一手は、同時に動いたので受け取らない(次の自分の番で受け取る)。
人物役は一手を入れるときに、一手を向けた相手(`to`)を名指しできる。相手がその場にいれば、その相手の番の行をすぐ足し(掛け合いを
語り部が一手ずつ組み直さずに続けるため)、名指しが無ければ番は語り部に戻る。

要求は、その人物にだけ見える・聞こえること(`sense`)・この手番でする行動と言う中身(`want`。プロットから来たもの)・返す範囲(`range`)に
分けて持つ。人物役には見出しを付けずに一つの本文にして渡す(見出しを付けると、人物役は指図として受け取り、内心に指図が混ざった)。
一手は、行動・セリフ・内心を起きた順に並べた `beats` と、狙い(`aim`)。
プロットから外れたかは、語り部がプロットと進行を突き合わせて決める(人物役に want ごとの答えを返させない)。
ほかの人物には行動とセリフだけが、見聞きする人物から見た名前(知り合いなら名前か呼び名、知らない相手なら見た目の呼び名)で届く。

行のファイルは語り部だけが書き、一手はその行の人物役だけが行ごとのファイルに書く。同時に動く人物役が一つのファイルを
書き合わないので、鍵が要らない。
一手ごとに起こすコマンドなので、pydantic・sqlalchemy を読み込まない(読み込むだけで一回に 0.3〜0.5 秒かかる)。
時刻を数える話の暦は、`stage` で db から読んだときに写しておく。
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from data_access_logic.character.time_sense import TimeSense
from db.stamp import Calendar, Stamp, StampError, using_calendar

ROOT = Path(__file__).resolve().parents[2] / ".cache" / "episode_session"
# 行の形を変えたら上げる。形の違う古いファイルは読まずに断る(掛け合いのあいだだけのファイルなので、読み替えない)
VERSION = 3

CHARACTER = "人物"
NARRATION = "語り"
# 人物役が番を返す先として名指す、語り部の呼び名
NARRATOR = "語り部"
# 一手を向けられた相手に足す番の行の、返す範囲
PASSED_RANGE = "この場での一手"

ACTION = "action"
SPEECH = "speech"
THOUGHT = "thought"
BEAT_TYPES = (ACTION, SPEECH, THOUGHT)
WANT_TYPES = (ACTION, SPEECH)

TURN_KEYS = {"character_id", "time", "sense", "want", "range", "witness_ids", "seen_as", "said"}
ADD_KEYS = {"narration", "witness_ids", "simultaneous", "time", "turns", "introduce"}
OUTCOME_KEYS = {"histories", "met", "ties", "worn", "removed", "moved_to", "learned", "habits", "motivations"}
MET_KEYS = {"name", "relation", "history"}
TIE_KEYS = {"name", "history"}
HABIT_KEYS = {"situation", "partner", "text", "replaces"}
MOTIVATION_KEYS = {"id", "strength", "text"}


@dataclass
class Request:
    sense: str = ""
    want: list[dict[str, str]] = field(default_factory=list)
    range: str = ""

    def text(self) -> str:
        """人物役に渡す要求。見出しを付けずに、感じること → する行動・言う中身 → 返す範囲 の順に並べる。"""
        # 台詞は「」で括らない(語り部は中身で書く。括ると人物役がそのまま言う)
        return "\n".join(part for part in (self.sense, *(item["value"] for item in self.want), self.range) if part.strip())


@dataclass
class Answer:
    beats: list[dict[str, str]]
    aim: str | None = None

    def shown(self) -> str:
        """ほかの人物に見える・聞こえる一手(行動とセリフ。内心は入れない)。"""
        return shown_beats(self.beats)


@dataclass
class Record:
    id: int
    kind: str
    time: str | None
    witnesses: list[int]
    # 語りの行の文
    text: str = ""
    # 人物の行だけが持つ
    character_id: int | None = None
    request: Request | None = None
    # 前の手番と同時に動く手番
    simultaneous: bool = False
    # 見聞きする人物ごとの、この行の人物の見え方(名前・呼び名・見た目の呼び名)。足したときに決める
    shown_as: dict[int, str] = field(default_factory=dict)
    # 一手は行ごとのファイルにあり、読んだときに入る
    answer: Answer | None = None


@dataclass
class SessionState:
    episode_id: int
    # 登場人物の id と名前。`stage` で写す
    cast: dict[int, str] = field(default_factory=dict)
    # 「見聞きする人物の id:動く人物の id」→ 見聞きする人物が呼ぶ名前。話の時刻に知り合いの組だけ。`stage` で写し、名乗り合えば足す
    names: dict[str, str] = field(default_factory=dict)
    # 話の暦(`Calendar.to_json`)。`stage` で写す。空なら西暦
    calendar: dict[str, Any] | None = None
    # 消した行の id を使い直さない(止めた人物役が古い行の id に一手を入れないように)
    next_id: int = 1
    records: list[Record] = field(default_factory=list)
    # 差分を db に入れ終えた(本文を確定した)か。行を消して演じ直せば戻る
    applied: bool = False


def shown_beats(beats: list[dict[str, str]]) -> str:
    """行動とセリフを起きた順に「行動「セリフ」行動」と並べる。内心は入れない。"""
    text = ""
    previous = None
    for beat in beats:
        if beat["type"] == SPEECH:
            text += f"「{beat['value']}」"
        elif beat["type"] == ACTION:
            text += ("、" if previous == ACTION else "") + beat["value"]
        else:
            continue
        previous = beat["type"]
    return text


def _key(witness_id: int, actor_id: int) -> str:
    return f"{witness_id}:{actor_id}"


def _record_from_json(value: dict[str, Any]) -> Record:
    request = value.get("request")
    return Record(id=value["id"], kind=value["kind"], time=value["time"], witnesses=value["witnesses"], text=value["text"],
                  character_id=value["character_id"], request=None if request is None else Request(**request),
                  simultaneous=value["simultaneous"],
                  shown_as={int(witness): name for witness, name in value["shown_as"].items()})


class SessionStore:
    def __init__(self, episode_id: int):
        self.episode_id = episode_id
        self.dir = ROOT / f"e{episode_id}"

    @property
    def _session_path(self) -> Path:
        return self.dir / "session.json"

    def _answer_path(self, record_id: int) -> Path:
        return self.dir / "answers" / f"{record_id}.json"

    def _raw(self) -> dict[str, Any] | None:
        return json.loads(self._session_path.read_text(encoding="utf-8")) if self._session_path.exists() else None

    def load(self) -> SessionState:
        """行と、人物役の入れた一手を合わせて読む。"""
        value = self._raw()
        if value is None:
            return SessionState(episode_id=self.episode_id)
        if value.get("version") != VERSION:
            raise ValueError(f"話 id={self.episode_id} の手番のファイルは前の形で書かれている。"
                             f"clear --episode {self.episode_id} で消してから回す")
        session = SessionState(episode_id=self.episode_id, cast={int(key): name for key, name in value["cast"].items()},
                               names=value["names"], calendar=value.get("calendar"), next_id=value["next_id"],
                               records=[_record_from_json(record) for record in value["records"]],
                               applied=value.get("applied", False))
        for record in session.records:
            path = self._answer_path(record.id)
            if record.kind == CHARACTER and path.exists():
                record.answer = Answer(**json.loads(path.read_text(encoding="utf-8")))
        return session

    def _save(self, session: SessionState) -> None:
        # 一手は行ごとのファイルにあるので、行のファイルには書かない
        records = [{key: value for key, value in asdict(record).items() if key != "answer"} for record in session.records]
        state = {key: value for key, value in asdict(session).items() if key not in ("records", "episode_id")}
        _write(self._session_path, {"version": VERSION, **state, "records": records})

    def set_stage(self, cast: dict[int, str], names: dict[tuple[int, int], str],
                  calendar: dict[str, Any] | None = None) -> None:
        """語り部が db から読んだ登場人物と、知り合いの組ごとの呼ぶ名前(見聞きする人物, 動く人物)と、話の暦を写す。行はそのまま残す。"""
        session = self.load()
        session.cast = cast
        session.names = {_key(witness, actor): name for (witness, actor), name in names.items()}
        session.calendar = calendar
        self._save(session)

    def add(self, value: dict[str, Any]) -> list[Record]:
        """語り部が、手番の要求の行を並べた順に足す(`tool.episode_session add` の JSON)。

        `narration` を渡すと、その場の何人もに見える・聞こえる状況を語りの行として手番の前に一つだけ足し、
        `witness_ids` の人物と、同じく足す手番の人物それぞれの次の番で届ける。手番の人物の一手も、見聞きする人物(手番の `witness_ids`、
        渡さなければ `witness_ids`)の次の番で届く。一手は、見聞きする人物から見た名前で届く。知り合いでない見聞きする人物がいれば、
        手番の `seen_as`(見た目の呼び名。「背の高い女」)が要る。
        手番にも全体にも `witness_ids` を渡さなければ断る(渡し忘れると、一手が誰にも届かないまま進む)。誰にも見せないなら [] を渡す。
        語りの行の時刻は `time`、渡さなければ一つ目の手番の時刻。手番を足さずに語りだけを足すときは `time` が要る。
        `said` を渡した手番は、その人物がもう言った・したこと(下書き・作者の入力)を一手の入った行として足す(番は開かない)。
        `introduce` の組([人物 id, 人物 id])は、名乗り合ったので、この行から後は互いに名前で届く。
        """
        _check_keys(value, ADD_KEYS, "add")
        turns = value.get("turns", [])
        for turn in turns:
            _check_keys(turn, TURN_KEYS, "turns の手番")
        narration = value.get("narration")
        witness_ids = value.get("witness_ids")
        time = value.get("time")
        session = self.load()
        if not session.cast:
            raise ValueError(f"話 id={self.episode_id} の材料を読んでいない。先に stage --episode {self.episode_id} を打つ")
        for pair in value.get("introduce") or []:
            if len(pair) != 2 or any(id_ not in session.cast for id_ in pair):
                raise ValueError(f"introduce の組 {pair} は登場人物二人の id でない")
            first, second = pair
            session.names[_key(first, second)] = session.cast[second]
            session.names[_key(second, first)] = session.cast[first]
        if narration is not None and not narration.strip():
            raise ValueError("narration が空")
        if not turns and narration is None and not value.get("introduce"):
            raise ValueError("turns か narration のどちらかが要る")
        # 語りは手番の人物にも届くので、一人きりの場面は手番に [] を添えればよい
        if narration is not None and not witness_ids and (witness_ids is None or not turns):
            raise ValueError("narration には、見聞きする人物(witness_ids)が要る")
        if narration is not None and not turns and time is None:
            raise ValueError("手番を足さずに語りだけを足すときは、語りの時刻(time)が要る")
        requests = [_request(turn) for turn in turns]
        saids = [None if turn.get("said") is None else _answer(turn["said"], None) for turn in turns]
        for turn, request, said in zip(turns, requests, saids):
            if "character_id" not in turn:
                raise ValueError("turns の手番に、動く人物(character_id)が無い")
            if turn["character_id"] not in session.cast:
                raise ValueError(f"人物 id={turn['character_id']} は話 id={self.episode_id} の登場人物でない")
            if said is None and not request.text():
                raise ValueError(f"人物 id={turn['character_id']} の手番に、要求(sense・want・range のどれか)が無い")
            if said is not None and request.want:
                raise ValueError(f"人物 id={turn['character_id']} の手番は said(もう言った・したこと)なので、want を付けない")
            if turn.get("witness_ids") is None and witness_ids is None:
                raise ValueError(
                    f"人物 id={turn['character_id']} の手番に、見聞きする人物(witness_ids)が無い。"
                    "その場で見える・聞こえる人物を渡す(誰にも見せないなら [] を渡す)")
        for character_id in {*(witness_ids or []), *(id_ for turn in turns for id_ in turn.get("witness_ids") or [])}:
            if character_id not in session.cast:
                raise ValueError(f"witness_ids の人物 id={character_id} は話 id={self.episode_id} の登場人物でない")
        # 人物役は番の行の時刻を「いま」として受け取るので、話の暦で読めない時刻は足す前に断る
        for given in (time, *(turn.get("time") for turn in turns)):
            if given:
                _parsed(session, given)

        added = []
        if narration is not None:
            added.append(Record(id=0, kind=NARRATION, time=time or (turns[0].get("time") if turns else None),
                                witnesses=list(dict.fromkeys([*(witness_ids or []), *(turn["character_id"] for turn in turns)])),
                                text=narration))
        for index, (turn, request, said) in enumerate(zip(turns, requests, saids)):
            character_id = turn["character_id"]
            witnesses = [id_ for id_ in dict.fromkeys(witness_ids if turn.get("witness_ids") is None else turn["witness_ids"])
                         if id_ != character_id]
            shown_as = {}
            for witness_id in witnesses:
                name = session.names.get(_key(witness_id, character_id)) or turn.get("seen_as")
                if not name:
                    raise ValueError(
                        f"人物 id={witness_id} は人物 id={character_id} と知り合いでない。手番に seen_as(その人物から見た"
                        "見た目の呼び名。appearance で読む)を渡す。名乗り合ったら introduce で組を渡す")
                shown_as[witness_id] = name
            # 組の頭(一つ目)は前の手番と組にならない
            record = Record(id=0, kind=CHARACTER, character_id=character_id, time=turn.get("time"), witnesses=witnesses,
                            request=request, simultaneous=bool(value.get("simultaneous")) and index > 0, shown_as=shown_as)
            record.answer = said
            added.append(record)
        for record in added:
            record.id = session.next_id
            session.next_id += 1
            if record.answer is not None:
                _write(self._answer_path(record.id), asdict(record.answer))
        session.records += added
        self._save(session)
        return added

    def turn(self, character_id: int) -> dict[str, Any]:
        """人物役が、いま自分の番か(turn。行・見聞きしたこと・要求)、待つか(waiting)を読む。"""
        session = self.load()
        own = next((record for record in session.records
                    if record.character_id == character_id and record.answer is None), None)
        if own is None or own.id not in {record.id for record in _current_turns(session)}:
            return {"status": "waiting"}
        # 要求は見出しの無い一続きの文で渡す(プロットの行を「作者の意図」の枠で渡すと、内心に物語の外が混ざった)
        return {"status": "turn", "record": {"id": own.id, **_when_lines(session, own), "seen": _seen_lines(session, own),
                                             "request": _request_text(own)}}

    def answer(self, record_id: int, beats: list[dict[str, str]], aim: str | None,
               to: str | None = None) -> tuple[Record, str]:
        """人物役が、自分の番の要求の行に一手を入れる。入れた一手と、語り部に返す一行(`終わった <id>: …`)を返す。

        `to` は一手を向けた相手の、人物役から見た呼び名(`seen` に出る名前)。その場にいる相手なら、その相手の番の行を足し、
        返す一行に `→ 番: <名前>(行 <id>)` を添える。省くか `語り部`、または引けない呼び名なら `→ 語り部` を添え、次は語り部が組む。"""
        session = self.load()
        record = next((record for record in session.records if record.id == record_id), None)
        if record is None:
            raise ValueError(f"id={record_id} の行が話 id={self.episode_id} のセッションに無い")
        if record.kind != CHARACTER:
            raise ValueError(f"id={record_id} は人物の行でない")
        if record.answer is not None:
            raise ValueError(f"id={record_id} にはもう一手が入っている")
        current = [row.id for row in _current_turns(session)]
        if record_id not in current:
            raise ValueError(f"id={record_id} はまだ番が来ていない(いまの番は id={current or None})")
        answer = _answer(beats, aim)
        to = (to or "").strip()
        target = None if to in ("", NARRATOR) else _addressee(session, record, to)
        record.answer = answer
        _write(self._answer_path(record_id), asdict(answer))
        passed = None
        # 組の手番は人物役どうしが同時に答えるので、行のファイルを書き合わないよう、番を渡さずに語り部へ返す。
        # 組の最後に答えた人物も、残りが埋まってからの一人なので、組かどうかは組の大きさで見る
        turns = _turn_rows(session)
        if target is not None and len(_group_of(turns, turns.index(record))) == 1:
            passed = self._pass_turn(session, record, target)
        return record, _reply(record, None if passed is None else f"{session.cast[target]}(行 {passed.id})")

    def _pass_turn(self, session: SessionState, record: Record, target: int) -> Record | None:
        """一手を向けられた相手の番の行を足す。相手の番がもう開いていればそれを返し、見聞きする人物の誰かに
        相手の見え方が決まっていなければ足さない(語り部が `seen_as` を付けて足す)。"""
        waiting = next((row for row in session.records if row.character_id == target and row.answer is None), None)
        if waiting is not None:
            return waiting
        witnesses = [id_ for id_ in dict.fromkeys([record.character_id, *record.witnesses]) if id_ is not None and id_ != target]
        shown_as = {}
        for witness_id in witnesses:
            name = session.names.get(_key(witness_id, target)) or _last_shown_as(session, target, witness_id)
            if not name:
                return None
            shown_as[witness_id] = name
        passed = Record(id=session.next_id, kind=CHARACTER, character_id=target, time=record.time, witnesses=witnesses,
                        request=Request(range=PASSED_RANGE), shown_as=shown_as)
        session.next_id += 1
        session.records.append(passed)
        self._save(session)
        return passed

    def played(self, character_id: int) -> list[dict[str, Any]]:
        """人物役が、自分がもう動いた手番(見聞きしたこと・要求と自分の一手)を、手番の順に読む。
        手番をある行から演じ直すとき、起こし直した人物役がそれまでの場面を掴み直すために読む。"""
        session = self.load()
        return [{"id": record.id, **_when_lines(session, record), "seen": _seen_lines(session, record),
                 **({"request": _request_text(record)} if _request_text(record) else {}),
                 "beats": record.answer.beats, **({"aim": record.answer.aim} if record.answer.aim else {})}
                for record in session.records if record.character_id == character_id and record.answer is not None]

    def speeches(self) -> list[dict[str, Any]]:
        """人物の行のセリフを手番の順に(本文にそのまま載っているかを確かめるのに)。"""
        session = self.load()
        return [{"id": record.id, "character": session.cast.get(record.character_id or 0), "speech": beat["value"]}
                for record in session.records if record.answer is not None
                for beat in record.answer.beats if beat["type"] == SPEECH]

    def text(self) -> str:
        """本文の材料で設定と照らす語を挙げる元(`episode/brief.py`)。語り・人物にだけ見えること・一手(行動・セリフ・内心・狙い)を
        手番の順に並べたもの。プロットから写した行動・言う中身と返す範囲は、プロットからもう挙げているので入れない。
        差分を入れ終えた行は、本文に直す前の呼び名が残っているので挙げない。"""
        session = self.load()
        if session.applied:
            return ""
        parts = []
        for record in session.records:
            parts.append(record.text)
            if record.request is not None:
                parts.append(record.request.sense)
            if record.answer is not None:
                parts += [beat["value"] for beat in record.answer.beats] + [record.answer.aim or ""]
        return "\n".join(part for part in parts if part)

    def actor_time(self, character_id: int) -> str | None:
        """人物役がいる時刻。その人物の時刻の入った一番新しい手番の行の時刻(無ければ None。話の時刻で読む)。"""
        times = [record.time for record in self.load().records if record.character_id == character_id and record.time]
        return times[-1] if times else None

    def close(self, character_id: int, value: dict[str, Any]) -> dict[str, Any]:
        """人物役が、演じ終えた話の自分の差分を書く(`data_access_logic/episode/outcomes.py` の `CharacterOutcome` の形)。
        知り合った相手と、すでに関係のある相手(`ties`)は名前で受け、登場人物の id に直す。モチベーションの増減(`motivations`)は、本人の行の id(新しい思いは null)・
        強さ(果たした・消えたなら 0)・内容(強さが変わっただけなら null)で受け、人物モードの増減(`MotivationChange`)の形に直す。
        身についた癖(`habits`)は、相手を名前(限らなければ null)・変わった前の癖を `knowledge` の癖id で受け、癖の増減(`NuanceChangeDraft`)の形に直す。
        直した形を確かめてから書くので、崩れは本文を確定して入れる前、人物役がまだ直せるうちに分かる。書き直せば置き換わる。"""
        # 手番のコマンドを軽く保つため、close の中でだけ読む(モジュールの頭の docstring)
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
        rest = {key: item for key, item in value.items() if key not in ("habits", "motivations", "met", "ties")}
        outcome = {**rest, "character_id": character_id, "met": met, "ties": ties, "nuance_changes": habits}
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
        """人物役の書いた差分(モチベーションの増減を除く)と、モチベーションの増減。登場人物の順。"""
        outcomes = [json.loads(path.read_text(encoding="utf-8"))
                    for character_id in self.load().cast if (path := self._outcome_path(character_id)).exists()]
        return ([{key: value for key, value in outcome.items() if key != "motivations"} for outcome in outcomes],
                [change for outcome in outcomes for change in outcome.get("motivations") or []])

    def mark_applied(self) -> None:
        session = self.load()
        session.applied = True
        self._save(session)

    def _outcome_path(self, character_id: int) -> Path:
        return self.dir / "outcomes" / f"{character_id}.json"

    def clear(self, from_record_id: int | None = None) -> list[Record]:
        """行を消す(`from_record_id` を渡すと、その行から後(その行を含む)だけ)。登場人物・知り合いの組は残す。消した行を返す。
        前の行が残ると、人物役に前の場面が届くので、手番を演じ直す前に消す。人物役の差分は、演じ直せば古くなるので消す。
        前の形のファイルも、全部を消すときは読まずに消せる(行の id は使い直さないよう、次の id だけを読む)。"""
        raw = self._raw()
        if from_record_id is None and raw is not None and raw.get("version") != VERSION:
            for path in (self.dir / "answers").glob("*.json"):
                path.unlink()
            for path in (self.dir / "outcomes").glob("*.json"):
                path.unlink()
            _write(self._session_path, {"version": VERSION, "cast": {}, "names": {}, "calendar": None,
                                        "next_id": raw.get("next_id", 1), "records": []})
            return []
        session = self.load()
        if from_record_id is not None and all(record.id != from_record_id for record in session.records):
            raise ValueError(f"id={from_record_id} は話 id={self.episode_id} のセッションの行でない")
        dropped = [record for record in session.records if from_record_id is None or record.id >= from_record_id]
        session.records = [record for record in session.records if record not in dropped]
        session.applied = False
        for record in dropped:
            self._answer_path(record.id).unlink(missing_ok=True)
        for character_id in session.cast:
            self._outcome_path(character_id).unlink(missing_ok=True)
        if self._session_path.exists():
            self._save(session)
        return dropped


def _request(turn: dict[str, Any]) -> Request:
    want = turn.get("want") or []
    for item in want:
        if not isinstance(item, dict) or item.get("type") not in WANT_TYPES or not str(item.get("value") or "").strip():
            raise ValueError(f"want の行 {item} は {{\"type\": {'|'.join(WANT_TYPES)}, \"value\": 空でない文}} でない")
        if item["type"] == SPEECH and any(mark in item["value"] for mark in "「」"):
            raise ValueError(f"want の speech「{item['value']}」に「」がある。台詞の文言でなく、言う中身で書く(言い回しは人物役が決める)")
    return Request(sense=turn.get("sense") or "", want=[{"type": item["type"], "value": item["value"]} for item in want],
                   range=turn.get("range") or "")


def _answer(beats: list[dict[str, str]], aim: str | None) -> Answer:
    for beat in beats:
        if not isinstance(beat, dict) or beat.get("type") not in BEAT_TYPES or not str(beat.get("value") or "").strip():
            raise ValueError(f"beat {beat} は {{\"type\": {'|'.join(BEAT_TYPES)}, \"value\": 空でない文}} でない")
    if not any(beat["type"] in WANT_TYPES for beat in beats):
        raise ValueError("行動かセリフの beat が無い(動かないときも、行動に「黙って見ている」などと書く)")
    return Answer(beats=[{"type": beat["type"], "value": beat["value"]} for beat in beats], aim=aim or None)


def _reply(record: Record, passed: str | None = None) -> str:
    """人物役が語り部に返す一行。番を渡した相手(`名前(行 <id>)`)が無ければ、番は語り部に戻る。"""
    assert record.answer is not None
    return f"終わった {record.id}: {record.answer.shown()} → {'番: ' + passed if passed else NARRATOR}"


def _addressee(session: SessionState, record: Record, to: str) -> int | None:
    """人物役が名指した相手の人物 id。その場で見聞きしている相手の、人物役から見た呼び名で引く。
    語りにだけ出た初対面の相手などは引けないので、断らずに None を返す(番は語り部に戻る)。"""
    me = record.character_id
    assert me is not None
    known = {}
    for other in record.witnesses:
        for name in (session.names.get(_key(me, other)), _last_shown_as(session, other, me)):
            if name:
                known[name] = other
    return known.get(to)


def _last_shown_as(session: SessionState, actor_id: int, witness_id: int) -> str | None:
    """`witness_id` の人物から見た、`actor_id` の人物の一番新しい見え方。"""
    return next((row.shown_as[witness_id] for row in reversed(session.records)
                 if row.character_id == actor_id and witness_id in row.shown_as), None)


def _request_text(record: Record) -> str:
    return "" if record.request is None else record.request.text()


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


def _turn_rows(session: SessionState) -> list[Record]:
    return [record for record in session.records if record.kind == CHARACTER]


def _group_of(turns: list[Record], index: int) -> list[Record]:
    """`turns[index]` と同時に動く組(組でなければその行だけ)。"""
    start = index
    while start > 0 and turns[start].simultaneous:
        start -= 1
    end = index + 1
    while end < len(turns) and turns[end].simultaneous:
        end += 1
    return turns[start:end]


def _current_turns(session: SessionState) -> list[Record]:
    """いま番の開いている行。一番古いまだ動いていない行と、それと同じ組のまだ動いていない行。"""
    turns = _turn_rows(session)
    first = next((index for index, record in enumerate(turns) if record.answer is None), None)
    if first is None:
        return []
    return [record for record in _group_of(turns, first) if record.answer is None]


def _calendar(session: SessionState) -> Calendar | None:
    return None if session.calendar is None else Calendar.from_json(session.calendar)


def _parsed(session: SessionState, time: str) -> Stamp | None:
    """手番の時刻を、話の暦で読む。読めなければ、語り部に直させる。"""
    try:
        with using_calendar(_calendar(session)):
            return Stamp.parse(time)
    except StampError as error:
        raise ValueError(f"time を話の暦の時刻として読めない: {error}") from error


def _quietly_parsed(session: SessionState, time: str) -> Stamp | None:
    try:
        return _parsed(session, time)
    except ValueError:
        return None


def _when_lines(session: SessionState, record: Record) -> dict[str, Any]:
    """番の行の時刻を、人物の感じ方で言う。今の時刻(年は抜く。暦の長さは knowledge で渡すので添えない)と、
    前の自分の番から一時間を超えて経っていれば、その隔たり。時刻の無い行・読めない時刻の行には何も足さない
    (読めないことは人物役に出さない。時刻の文には年が入るので)。"""
    if not record.time:
        return {}
    sense = TimeSense(_calendar(session))
    previous = next((row.time for row in reversed(session.records)
                     if row.character_id == record.character_id and row.id < record.id and row.time), None)
    now = _quietly_parsed(session, record.time)
    if now is None:
        return {}
    before = None if previous is None else _quietly_parsed(session, previous)
    told: dict[str, Any] = {"いま": sense.now_for_prompt(now, reckoning=False)}
    span = None if before is None or before > now else sense.span(before, now)
    if span is not None:
        told["前の番から"] = span
    return told


def _seen_lines(session: SessionState, record: Record) -> list[str]:
    """`record` の人物が、前の自分の番から `record` までに見聞きした語りと、ほかの人物の一手(行動とセリフ)。
    ほかの人物は、`record` の人物から見た名前(足したときに決めた見え方)で出す。
    手番は id の順に回るので、前の番より手前の行は、前の番で受け取っている。"""
    me = record.character_id
    previous = max((row.id for row in session.records if row.character_id == me and row.id < record.id), default=0)
    turns = _turn_rows(session)
    index = next(index for index, row in enumerate(turns) if row.id == record.id)
    together = {row.id for row in _group_of(turns, index)}
    lines = []
    for row in session.records:
        if not previous < row.id < record.id or row.id in together or me not in row.witnesses:
            continue
        if row.kind == NARRATION:
            lines.append(row.text)
        elif row.character_id != me and row.answer is not None and me is not None:
            lines.append(f"{row.shown_as.get(me, '誰か')}: {row.answer.shown()}")
    return lines
