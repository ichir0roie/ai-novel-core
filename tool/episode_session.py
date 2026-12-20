#!/usr/bin/env python3
"""話のセッション(語り部と人物役の手番)を、手元でも web のセッションでも同じコマンドで扱う。

手番の行は db に置かず、手元のファイル(`data_access_logic/episode_session/store.py`)に持つ。掛け合いの前に読む材料
(knowledge・stage)・語を引く ideas は、手元は入口を直に回し、web のセッション(`CLAUDE_CODE_REMOTE=true`)は API の入口を呼ぶ。
人物役は表を見張らない。語り部が番の行の id を人物役に送り、人物役はその行だけを読んで一手を入れる。
人物役がはじめに読む材料(knowledge・played)は標準出力に出さずファイルに書き、そのパスを出す(Read で最後まで読む)。

    人物役: knowledge / style / ideas / played / turn / answer / close(演じ終えた話の自分の差分とモチベーションの増減)
    語り部: resolve-knowledge(話・プロットに出てきたアイデアの呼び名・場所の来歴を、知った登場人物の知る相手に足す)/ knower-gaps / stage(登場人物と知り合いの組を手番のファイルに写す)/ appearance / add / wait / add-ideas / moves / read
    本文を確定したあと: apply(人物役の差分・モチベーションの増減を db に入れる)
    演じ直す前・掛け合いを終えたとき: clear(--from で、その行から後だけ)

    .venv/bin/python -m tool.episode_session turn --episode 102 --character 1 --record 1290
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from data_access_logic.episode_session.store import ANSWER_FIELDS, Record, SessionStore
from data_access_logic.logs import configure_logging


# 長い Bash の結果は Claude Code が頭だけを見せてファイルに逃がし、人物役は逃がされた先を読み落としたまま演じた
# (知り合いを知らない人として返した)。人物の材料は数万字になるので、いつもファイルに書いて Read で読ませる。
# 語り部の材料(stage)も、話の周りの出来事の本文が入って長いので同じにする
FILE_COMMANDS = ("knowledge", "played", "stage")
OUT_DIR = Path(__file__).resolve().parent.parent / ".cache" / "episode_session"
_WAIT_INTERVAL_SECONDS = 2
# 語り部が行を足す前に番の知らせが届いても、行が足されるまで人物役が待てる長さ
_TURN_OPEN_SECONDS = 20


def call(entrance_id: str, args: dict[str, Any]) -> Any:
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        if entrance_id == "episode_session.add_ideas.AddIdeas":
            # 語の問いのベクトルをこのセッションで作って足す(`embedding/fill.py`)。ほかの入口は表の定義を読まずに速く呼ぶ
            from web_session.flows import run
            return run(entrance_id, args)
        from web_session.transport import run_entrance
        return run_entrance(entrance_id, args)
    from gui.api import interface
    return interface.call(interface.db_entrance_class(entrance_id), args)


def call_claude(entrance_id: str, args: dict[str, Any]) -> Any:
    """AI を回す入口(`CLAUDE_ENTRANCES`)。web のセッションは db の段だけを API に差し替えて回す。"""
    if os.environ.get("CLAUDE_CODE_REMOTE") == "true":
        from web_session.flows import run
        return run(entrance_id, args)
    from gui.api import interface
    return interface.call(interface.entrance_class(entrance_id), args)


def read_turn(store: SessionStore, character_id: int, record_id: int | None, open_seconds: float = 0) -> dict[str, Any]:
    """語り部に番を知らされた人物役が、その行(見聞きしたことと要求)を読む。`record_id` を省けば、いま開いている自分の番の行。
    語り部は行を足すのと番を知らせるのを同じ返答で並べるので、番がまだ開いていなければ `open_seconds` まで待ってから読む。
    それでも番でない(前の手番が埋まっていない)か、別の行が番なら、そのことを返す。"""
    deadline = time.monotonic() + open_seconds
    while True:
        state = store.turn(character_id)
        if state["status"] == "turn" or time.monotonic() >= deadline:
            break
        time.sleep(_WAIT_INTERVAL_SECONDS)
    if state["status"] == "turn" and record_id is not None and state["record"]["id"] != record_id:
        return {"status": "other", "record_id": state["record"]["id"]}
    return state


def _turn_from_args(args: argparse.Namespace) -> dict[str, Any]:
    """引数で渡した手番一つ(と語り)を、`SessionStore.add` の形にする。"""
    if args.character is None and args.narration is None:
        raise ValueError("--turns か、--character と --request(語りだけなら --narration)を渡す")
    value: dict[str, Any] = {"turns": []}
    if args.witness is not None:
        value["witness_ids"] = [int(id_) for id_ in args.witness.split(",") if id_.strip()]
    if args.narration is not None:
        value["narration"] = args.narration
    if args.character is None:
        value["time"] = args.time
    else:
        value["turns"] = [{"character_id": args.character, "request": args.request or "", "time": args.time}]
    return value


def _name(record: Record, cast: dict[int, str]) -> str | None:
    return None if record.character_id is None else cast.get(record.character_id)


def _row(record: Record, cast: dict[int, str]) -> dict[str, Any]:
    """語り部の読む行。人物は名前だけにする。"""
    row = asdict(record)
    del row["character_id"]
    return {"id": row.pop("id"), "kind": row.pop("kind"), "character": _name(record, cast), **row}


def _answer(record: Record, cast: dict[int, str]) -> dict[str, Any]:
    """返った一手。要求は語り部が書いたばかりなので返さない。"""
    return {"id": record.id, "character": _name(record, cast), **{name: getattr(record, name) for name in ANSWER_FIELDS}}


def moves(store: SessionStore, after: int) -> dict[str, Any]:
    """`after` より後の手番のうち、一手の入ったものと、まだ埋まっていない行の id。待たない。"""
    session = store.load()
    turns = [record for record in session.records if record.character_id is not None and record.id > after]
    return {"answers": [_answer(record, session.cast) for record in turns if record.action is not None],
            "pending": [record.id for record in turns if record.action is None]}


def wait(store: SessionStore, record_ids: list[int], timeout_seconds: int) -> dict[str, Any]:
    """`record_ids` の手番に一手が入るまで待つ。一手そのものは返さない(語り部は人物役の返り `終わった <id>: …` で読み、
    同じ一手を二度読まない)。待ちきれなければ、まだ埋まっていない行の id を返す。"""
    deadline = time.monotonic() + timeout_seconds
    while True:
        records = {record.id: record for record in store.load().records}
        unknown = [record_id for record_id in record_ids if record_id not in records]
        if unknown:
            raise ValueError(f"手番のファイルに無い行: {unknown}")
        pending = [record_id for record_id in record_ids if records[record_id].action is None]
        if not pending:
            return {"filled": record_ids}
        if time.monotonic() >= deadline:
            return {"filled": [record_id for record_id in record_ids if record_id not in pending], "pending": pending}
        time.sleep(_WAIT_INTERVAL_SECONDS)


def stage(store: SessionStore) -> Any:
    """語り部の材料を db から読み、登場人物と知り合いの組を手番のファイルに写す(行は残す)。"""
    result = call("episode_session.read_stage.ReadStage", {"episode_id": store.episode_id})
    # 手番の行の時刻を、人物役に話の暦で言うため(`SessionStore.turn`)
    scope = call("story.read_scope.ReadScope", {"args": {"episode_id": store.episode_id}})
    store.set_stage({member["人物id"]: member["名前"] for member in result["登場人物"]},
                    [tuple(relation["人物id"]) for relation in result["知り合い"]], scope["calendar"])
    return result


def apply(store: SessionStore) -> Any:
    """人物役の差分・モチベーションの増減を、AI を挟まずに入れる。"""
    session = store.load()
    outcomes = store.outcomes()
    written = {outcome["character_id"] for outcome in outcomes}
    applied = call("episode.apply_outcomes.ApplyOutcomes", {
        "episode_id": store.episode_id, "outcomes": outcomes, "motivations": store.motivation_changes()})
    return {**applied, "差分の無い人物": [name for id_, name in session.cast.items() if id_ not in written]}


def _knowing(episode_id: int | None, character_id: int, time: str | None) -> dict[str, Any]:
    """人物が知ることを読む話・時刻。話のときは、その人物の一番新しい手番の時刻(無ければ話の時刻)で読む。"""
    if episode_id is None:
        return {"time": time}
    actor_time = SessionStore(episode_id).actor_time(character_id)
    return {"episode_id": episode_id} | ({} if actor_time is None else {"time": actor_time})


def _read_json(path: str) -> Any:
    """JSON をファイルか、- なら標準入力から読む。"""
    return json.loads(sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8"))


def _out_name(args: argparse.Namespace) -> str:
    """書き出すファイルの名。人物役は何人も同時に動くので、コマンドと話・人物・行で分ける。"""
    parts = [args.command] + [f"{key[0]}{getattr(args, key)}" for key in ("episode", "character", "record", "after")
                              if getattr(args, key, None) is not None]
    # 人物役はこの名のパスを読むので、時刻の桁(年の数)をそのまま名に入れない
    if getattr(args, "time", None):
        parts.append("t" + hashlib.sha256(args.time.encode("utf-8")).hexdigest()[:10])
    return "-".join(parts)


def write_file(result: Any, name: str) -> dict[str, Any]:
    """結果の JSON をファイルに書き、そのパスと大きさを返す。"""
    text = json.dumps(result, ensure_ascii=False, indent=2)
    path = OUT_DIR / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return {"file": str(path), "chars": len(text), "lines": text.count("\n") + 1,
            "note": "Read(allow_large)で最後の行まで読む"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    knowledge = commands.add_parser("knowledge", help="人物が、話のセッションでいる時刻(--time なら、その時刻)に知ることのできるデータを読む")
    ideas = commands.add_parser("ideas", help="手番の要求に出た語を、人物が知っているアイデアから引く")
    for knowing in (knowledge, ideas):
        knowing.add_argument("--character", type=int, required=True)
        moment = knowing.add_mutually_exclusive_group(required=True)
        moment.add_argument("--episode", type=int)
        moment.add_argument("--time", help="話を渡さないときの時刻(スキル call-character で歳を言って呼ぶとき)")
    ideas.add_argument("--word", action="append", required=True, help="引く語。いくつも渡すなら --word を重ねる")

    style = commands.add_parser("style", help="書き方(db の全体の行と範囲の行)を読む。一手・返事は人物役、差分の来歴は来歴、関係は関係の範囲")
    style.add_argument("--scope", default="人物役", choices=["人物役", "来歴", "関係"])
    style.add_argument("--episode", type=int, help="演じている話。人物役の範囲に、その話の作品(章)の指示を足す")

    played = commands.add_parser("played", help="自分がもう動いた手番(要求と自分の一手)を読む(起こし直されたときに)")
    played.add_argument("--episode", type=int, required=True)
    played.add_argument("--character", type=int, required=True)

    turn = commands.add_parser(
        "turn", help="語り部に知らされた番の行(見聞きしたことと要求)を読む。番がまだ開いていなければ、少しだけ待つ")
    turn.add_argument("--episode", type=int, required=True)
    turn.add_argument("--character", type=int, required=True)
    turn.add_argument("--record", type=int, help="語り部が送ってきた行の id。省けば、いま開いている自分の番の行")

    answer = commands.add_parser("answer", help="自分の番の行に一手を入れる")
    answer.add_argument("--episode", type=int, required=True)
    answer.add_argument("--record", type=int, required=True)
    answer.add_argument("--action", required=True)
    answer.add_argument("--thought")
    answer.add_argument("--speech")
    answer.add_argument("--aim")

    close = commands.add_parser(
        "close", help="演じ終えた話の、自分の差分を書く(JSON: histories・met(name・relation・history)・worn(name・description)・"
                      "removed・moved_to・habits(situation・partner・text・replaces)・motivations(id・strength・text))")
    close.add_argument("--episode", type=int, required=True)
    close.add_argument("--character", type=int, required=True)
    close.add_argument("--outcome", required=True, help="差分の JSON の文字列")

    apply = commands.add_parser(
        "apply", help="本文を確定したあと、人物役の差分を db に入れる(AI を挟まない)")
    apply.add_argument("--episode", type=int, required=True)

    appearance = commands.add_parser("appearance", help="初対面の相手から見て分かること(名前なし)を読む")
    appearance.add_argument("--character", type=int, required=True)
    appearance.add_argument("--time", required=True)
    # 時刻を話の暦で読むため(相手の人物が別の作品・作品の無い人物でも)
    appearance.add_argument("--episode", type=int, required=True)

    resolve_knowledge = commands.add_parser(
        "resolve-knowledge", help="話かプロットに出てきたアイデアの呼び名・場所の来歴のうち、登場人物が知ったものを AI に挙げさせ、"
                                  "知る相手に足す")
    knowledge_scope = resolve_knowledge.add_mutually_exclusive_group(required=True)
    knowledge_scope.add_argument("--episode", type=int)
    knowledge_scope.add_argument("--plot", type=int)

    knower_gaps = commands.add_parser(
        "knower-gaps", help="登場人物の来歴のうち、ほかの登場人物の名前が出るのに、その人物が知る相手に入っていない行を挙げる")
    knower_gaps.add_argument("--episode", type=int, required=True)

    stage_command = commands.add_parser(
        "stage", help="語り部が読む材料(プロット・場所・登場人物の表層・知り合いの組・話の周りの出来事)を読み、"
                      "登場人物と知り合いの組を手番のファイルに写す")
    stage_command.add_argument("--episode", type=int, required=True)

    add = commands.add_parser(
        "add", help="手番の要求の行を足す。手番一つ(と語り)なら引数で、組の手番・いくつもの手番は JSON のファイル(--turns。"
                    "narration・witness_ids・simultaneous・time と、turns の配列: character_id・time・request・witness_ids)で")
    add.add_argument("--episode", type=int, required=True)
    add.add_argument("--turns", help="JSON のファイル。- なら標準入力から読む")
    add.add_argument("--character", type=int, help="手番一つを引数で足すときの、動く人物の id")
    add.add_argument("--request", help="その人物への要求")
    add.add_argument("--witness", help="見聞きする人物の id をカンマで並べる。誰にも見せないなら空の文字列")
    add.add_argument("--time", help="手番(手番が無ければ語り)の作中の時刻")
    add.add_argument("--narration", help="手番の前に足す語り")

    add_ideas = commands.add_parser(
        "add-ideas", help="場面に出した新しい語をアイデアと照らし、当たらなければ候補として足す(JSON の配列: keyword・description・kind)")
    add_ideas.add_argument("--episode", type=int, required=True)
    add_ideas.add_argument("--ideas", required=True, help="JSON のファイル。- なら標準入力から読む")

    waiting = commands.add_parser(
        "wait", help="番を送った手番の行に一手が入るまで待つ。一手は出さない(人物役の返りで読む)")
    waiting.add_argument("--episode", type=int, required=True)
    waiting.add_argument("--record", type=int, action="append", required=True,
                         help="待つ行の id。組の手番(simultaneous)なら --record を重ねる")
    waiting.add_argument("--timeout", type=int, default=600, help="待つ秒数の上限")

    answers = commands.add_parser("moves", help="--after より後の手番の一手と、まだ埋まっていない行を読む。待たない")
    answers.add_argument("--episode", type=int, required=True)
    answers.add_argument("--after", type=int, default=0)

    read = commands.add_parser("read", help="セッションの行をすべて読む")
    read.add_argument("--episode", type=int, required=True)

    clear = commands.add_parser("clear", help="話のセッションの行をすべて消す(手番を演じ直す前と、掛け合いを終えたときに)")
    clear.add_argument("--episode", type=int, required=True)
    clear.add_argument("--from", dest="from_record", type=int, help="この行の id から後(この行を含む)だけを消す")

    args = parser.parse_args()
    configure_logging()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        result = run(args)
    except ValueError as error:
        # 手番のファイルの断り(番でない・知り合いでないなど)は、語り部・人物役が読んで直せるよう一行で返す
        sys.exit(f"error: {error}")
    if args.command in FILE_COMMANDS:
        result = write_file(result, _out_name(args))
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run(args: argparse.Namespace) -> Any:
    match args.command:
        case "knowledge":
            return call("character.read_knowledge.ReadKnowledge",
                        {"character_id": args.character, **_knowing(args.episode, args.character, args.time)})
        case "style":
            # `db.schema` は import すると db を決めるので(web のセッションは db に繋がない)、範囲の値をそのまま渡す
            return call("style_preference.read_writing_style.ReadWritingStyle",
                        {"writing_style": {"scope": args.scope, "episode_id": args.episode}})
        case "close":
            try:
                outcome = json.loads(args.outcome)
            except json.JSONDecodeError as error:
                raise ValueError(f"--outcome が JSON でない: {error}") from error
            return SessionStore(args.episode).close(args.character, outcome)
        case "apply":
            return apply(SessionStore(args.episode))
        case "ideas":
            return call("character.read_known_ideas.ReadKnownIdeas", {
                "character_id": args.character, "words": args.word, **_knowing(args.episode, args.character, args.time)})
        case "played":
            return SessionStore(args.episode).played(args.character)
        case "turn":
            return read_turn(SessionStore(args.episode), args.character, args.record, _TURN_OPEN_SECONDS)
        case "answer":
            store = SessionStore(args.episode)
            record = store.answer(args.record, {"thought": args.thought, "action": args.action, "speech": args.speech,
                                                "aim": args.aim})
            return _answer(record, store.load().cast)
        case "appearance":
            return call("character.read_appearance.ReadAppearance",
                        {"character_id": args.character, "time": args.time, "episode_id": args.episode})
        case "resolve-knowledge":
            return call_claude("knowledge.resolve_knowledge.ResolveKnowledge",
                               {"episode_id": args.episode} if args.episode is not None else {"plot_id": args.plot})
        case "knower-gaps":
            return call("episode_session.read_knower_gaps.ReadKnowerGaps", {"episode_id": args.episode})
        case "stage":
            return stage(SessionStore(args.episode))
        case "add":
            store = SessionStore(args.episode)
            added = store.add(_read_json(args.turns) if args.turns else _turn_from_args(args))
            cast = store.load().cast
            return [_row(record, cast) for record in added]
        case "add-ideas":
            return call("episode_session.add_ideas.AddIdeas", {"episode_id": args.episode, "ideas": _read_json(args.ideas)})
        case "wait":
            return wait(SessionStore(args.episode), args.record, args.timeout)
        case "moves":
            return moves(SessionStore(args.episode), args.after)
        case "read":
            session = SessionStore(args.episode).load()
            return [_row(record, session.cast) for record in session.records]
        case "clear":
            return {"episode_id": args.episode, "deleted": SessionStore(args.episode).clear(args.from_record)}
    raise ValueError(f"知らないコマンド: {args.command}")


if __name__ == "__main__":
    main()
