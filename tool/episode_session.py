#!/usr/bin/env python3
"""話のセッション(語り部と人物役の手番)を、手元でも web のセッションでも同じコマンドで扱う。

手番の行は db に置かず、手元のファイル(`data_access_logic/episode_session/store.py`)に持つ。掛け合いの前に読む材料
(knowledge・stage)・語を引く ideas は、手元は入口を直に回し、web のセッション(`CLAUDE_CODE_REMOTE=true`)は API の入口を呼ぶ。
人物役は表を見張らない。語り部が人物役に番を知らせ、人物役はいま開いている自分の行だけを読んで一手を入れる。
長い結果は標準出力に出さずファイルに書き、そのパスを出す(Read で最後まで読む)。

    人物役: knowledge(起動のときは書き方と自分の手番も)/ ideas / played / turn / answer / close(演じ終えた話の自分の差分とモチベーションの増減。
            --outcome を省けば、欄の説明と来歴・関係の書き方)
    語り部: resolve-knowledge(話・プロットに出てきたアイデアの呼び名・場所の来歴を、知った登場人物の知る相手に足す)/ knower-gaps / stage(登場人物と知り合いの組を手番のファイルに写す)/ appearance / add / add-ideas / read / wants(プロットの行動・言う中身ごとの答え)
    本文を書いたあと: speech-check(人物役のセリフが本文にそのまま載っているか)/ apply(本文を確定したあと、人物役の差分・モチベーションの増減を db に入れる)
    演じ直す前・掛け合いを終えたとき: clear(--from で、その行から後だけ)

    .venv/bin/python -m tool.episode_session turn --episode 102 --character 1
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

from ai.instructions.materials import CLOSE_GUIDE
from data_access_logic.episode_session.store import ROOT, Record, SessionStore
from data_access_logic.logs import configure_logging


# 長い Bash の結果は Claude Code が頭だけを見せてファイルに逃がし、人物役は逃がされた先を読み落としたまま演じた
# (知り合いを知らない人として返した)。逃がされる長さ(約 3 万字)より十分短い所で切り、それより長い結果はファイルに書いて
# Read で読ませる。短い結果(空の played など)まで Read を挟まない
FILE_CHARS = 4000
OUT_DIR = ROOT
_WAIT_INTERVAL_SECONDS = 0.5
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


def read_turn(store: SessionStore, character_id: int, open_seconds: float = 0) -> dict[str, Any]:
    """語り部に番を知らされた人物役が、いま開いている自分の番の行(見聞きしたことと要求)を読む。
    語り部は行を足すのと番を知らせるのを同じ返答で並べるので、番がまだ開いていなければ `open_seconds` まで待ってから読む。
    それでも番でない(前の手番が埋まっていない)なら、そのことを返す。"""
    deadline = time.monotonic() + open_seconds
    while True:
        state = store.turn(character_id)
        if state["status"] == "turn" or time.monotonic() >= deadline:
            return state
        time.sleep(_WAIT_INTERVAL_SECONDS)


def _turn_from_args(args: argparse.Namespace) -> dict[str, Any]:
    """引数で渡した手番一つ(と語り)を、`SessionStore.add` の形にする。"""
    if args.character is None and args.narration is None:
        raise ValueError("--turns か、--character と要求(--sense・--want・--range)(語りだけなら --narration)を渡す")
    value: dict[str, Any] = {"turns": []}
    if args.witness is not None:
        value["witness_ids"] = [int(id_) for id_ in args.witness.split(",") if id_.strip()]
    if args.narration is not None:
        value["narration"] = args.narration
    if args.character is None:
        value["time"] = args.time
    else:
        turn = {"character_id": args.character, "time": args.time, "sense": args.sense, "range": args.range,
                "want": [{"type": kind, "value": text} for kind, text in args.want or []], "seen_as": args.seen_as}
        value["turns"] = [{key: item for key, item in turn.items() if item not in (None, [])}]
    return value


def _name(record: Record, cast: dict[int, str]) -> str | None:
    return None if record.character_id is None else cast.get(record.character_id)


def _compact(value: Any) -> Any:
    """空の欄(None・偽・空の文字列・空の辞書)を落とす。見聞きする人物の空のリストは「誰にも見せない」なので残す。"""
    if isinstance(value, dict):
        return {key: _compact(item) for key, item in value.items() if item not in (None, False, "", {})}
    if isinstance(value, list):
        return [_compact(item) for item in value]
    return value


def _row(record: Record, cast: dict[int, str]) -> dict[str, Any]:
    """語り部の読む行。人物は名前だけ、要求は人物役に渡した文にし、空の欄は出さない。一手(`answer`)の無い人物の行は、
    まだ埋まっていない手番。"""
    row = _compact({key: value for key, value in asdict(record).items() if key not in ("character_id", "shown_as")}
                   | {"request": record.request and record.request.text()})
    return {"id": row.pop("id"), "kind": row.pop("kind"), **({"character": _name(record, cast)} if record.character_id else {}),
            **row}


def _added(record: Record, cast: dict[int, str]) -> dict[str, Any]:
    """足した行。要求・語りは語り部が書いたばかりなので返さない。"""
    return {"id": record.id, "kind": record.kind, "character": _name(record, cast)}


def stage(store: SessionStore) -> Any:
    """語り部の材料を db から読み、登場人物と、知り合いの組ごとに呼ぶ名前と、話の暦を手番のファイルに写す(行は残す)。
    暦は手番の行の時刻を人物役に話の暦で言うためのもので、語り部は読まないので抜いて返す。"""
    result = call("episode_session.read_stage.ReadStage", {"episode_id": store.episode_id})
    cast = {member["人物id"]: member["名前"] for member in result["登場人物"]}
    names: dict[tuple[int, int], str] = {}
    # 呼び名でしか知らない相手は呼び名で届ける。関係の行が片方の向きにしか無ければ、もう片方からは名前で知っている
    for relation in result["知り合い"]:
        witness, actor = relation["人物id"]
        names[(witness, actor)] = relation.get("誰からの呼び名") or cast[actor]
    for (witness, actor) in list(names):
        names.setdefault((actor, witness), cast[witness])
    store.set_stage(cast, names, result.pop("暦", None))
    return result


def apply(store: SessionStore) -> Any:
    """人物役の差分・モチベーションの増減を、AI を挟まずに入れる。締めていない人物がいれば入れずに断る
    (入れたあとに足すと、締めた人物の差分が二重に入る)。変わったことの無い人物も、空の差分で締める。"""
    outcomes, motivations = store.written()
    closed = {outcome["character_id"] for outcome in outcomes}
    unclosed = [name for id_, name in store.load().cast.items() if id_ not in closed]
    if unclosed:
        raise ValueError(f"締めていない人物: {'・'.join(unclosed)}。その人物役に「話を締める」を送り、「締めた」を受けてから打つ")
    return call("episode.apply_outcomes.ApplyOutcomes", {
        "episode_id": store.episode_id, "outcomes": outcomes, "motivations": motivations})


def close(args: argparse.Namespace) -> Any:
    """`--outcome` があれば差分を書く(- なら標準入力の JSON)。無ければ、差分の欄の説明と、来歴・関係の書き方(範囲の行だけ。
    全体の行は起動のときに `knowledge --with-style` で読んでいる)を返す。締めるときに一度だけ読むので、人物役の定義に置かない。"""
    if args.outcome is None:
        return {"差分の欄": CLOSE_GUIDE, **{f"{scope}の書き方": call(
            "style_preference.read_writing_style.ReadWritingStyle",
            {"writing_style": {"scope": scope, "with_common": False}})["text"] for scope in ("来歴", "関係")}}
    try:
        outcome = json.loads(sys.stdin.read() if args.outcome == "-" else args.outcome)
    except json.JSONDecodeError as error:
        raise ValueError(f"--outcome が JSON でない: {error}") from error
    return SessionStore(args.episode).close(args.character, outcome)


def speech_check(store: SessionStore, text_path: str) -> dict[str, Any]:
    """人物役のセリフのうち、本文に字句のまま無いもの(空白・改行は見ない)。断らずに知らせる。"""
    body = "".join(Path(text_path).read_text(encoding="utf-8").split())
    speeches = store.speeches()
    return {"checked": len(speeches), "missing": [speech for speech in speeches if "".join(speech["speech"].split()) not in body]}


def knowledge(args: argparse.Namespace) -> dict[str, Any]:
    """人物の知ることのできるデータ。人物役の起動のときは、一手・返事の書き方(`--with-style`)と、
    もう動いた自分の手番(`--with-played`。空なら入れない)も一緒に入れ、読むのを一度で済ませる。"""
    result = call("character.read_knowledge.ReadKnowledge",
                  {"character_id": args.character, **_knowing(args.episode, args.character, args.time)})
    if args.with_style:
        # `db.schema` は import すると db を決めるので(web のセッションは db に繋がない)、範囲の値をそのまま渡す
        result["書き方"] = call("style_preference.read_writing_style.ReadWritingStyle",
                              {"writing_style": {"scope": "人物役", "episode_id": args.episode}})["text"]
    if args.with_played and args.episode is not None:
        played = SessionStore(args.episode).played(args.character)
        if played:
            result["自分がもう動いた手番"] = played
    return result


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
    """書き出すファイルの名。人物役は何人も同時に動くので、コマンドと話・人物で分ける。"""
    parts = [args.command] + [f"{key[0]}{getattr(args, key)}" for key in ("episode", "character", "after")
                              if getattr(args, key, None) is not None]
    # 人物役はこの名のパスを読むので、時刻の桁(年の数)をそのまま名に入れない
    if getattr(args, "time", None):
        parts.append("t" + hashlib.sha256(args.time.encode("utf-8")).hexdigest()[:10])
    return "-".join(parts)


def as_text(value: Any, depth: int = 0) -> str:
    """「見出し: 値」の文にする。JSON の括弧・引用符だけの行が材料の 3 割近くを占めたので、人物役の読む材料はこの形で書く。
    空の欄も見出しは残す(人物役の定義が見出しの名前で中身を指す)。"""
    pad = "  " * depth
    lines = []
    items = value.items() if isinstance(value, dict) else ((None, item) for item in value)
    for key, item in items:
        head = f"{pad}{key}:" if key is not None else f"{pad}-"
        if item in (None, "", [], {}):
            lines.append(f"{head} なし")
        elif isinstance(item, (dict, list)):
            lines.append(head)
            lines.append(as_text(item, depth + 1))
        else:
            lines.append(f"{head} " + str(item).replace("\n", "\n" + pad + "  "))
    return "\n".join(lines)


def write_file(result: Any, name: str, text_form: bool = False) -> dict[str, Any]:
    """結果をファイルに書き、そのパスと大きさを返す。`text_form` なら「見出し: 値」の文で、そうでなければ JSON で。"""
    text = as_text(result) if text_form else json.dumps(result, ensure_ascii=False, indent=2)
    path = OUT_DIR / f"{name}.{'txt' if text_form else 'json'}"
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
    knowledge.add_argument("--with-style", action="store_true",
                           help="一手・返事の書き方(全体の行・話の作品の指示・人物役の範囲の行)も入れる。起動のときに")
    knowledge.add_argument("--with-played", action="store_true", help="もう動いた自分の手番も入れる(空なら入れない)。起動のときに")
    ideas.add_argument("--word", action="append", required=True, help="引く語。いくつも渡すなら --word を重ねる")

    played = commands.add_parser("played", help="自分がもう動いた手番(要求と自分の一手)を読む(起こし直されたときに)")
    played.add_argument("--episode", type=int, required=True)
    played.add_argument("--character", type=int, required=True)

    turn = commands.add_parser(
        "turn", help="語り部に知らされた番の行(見聞きしたことと要求)を読む。番がまだ開いていなければ、少しだけ待つ")
    turn.add_argument("--episode", type=int, required=True)
    turn.add_argument("--character", type=int, required=True)

    answer = commands.add_parser("answer", help="自分の番の行に一手を入れる。語り部に返す一行(reply)が返る")
    answer.add_argument("--episode", type=int, required=True)
    answer.add_argument("--record", type=int, required=True)
    answer.add_argument("--beat", nargs=2, action="append", required=True, metavar=("TYPE", "VALUE"),
                        help="action(行動)・speech(セリフ)・thought(内心)と、その文。起きた順に重ねる")
    answer.add_argument("--aim", help="狙い(一文)")
    answer.add_argument("--verdict", nargs="+", action="append", metavar="STATUS [REASON]",
                        help="要求のする行動・言う中身一つずつへの答え(順に)。as_is・reworded・changed・skipped。"
                             "changed・skipped はその人物としてのわけを添える")

    close = commands.add_parser(
        "close", help="演じ終えた話の、自分の差分を書く。--outcome を省けば、差分の欄の説明と来歴・関係の書き方を返す")
    close.add_argument("--episode", type=int, required=True)
    close.add_argument("--character", type=int, required=True)
    close.add_argument("--outcome", help="差分の JSON。- なら標準入力から読む(ヒアドキュメントで渡す)")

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
                    "narration・witness_ids・simultaneous・time・introduce と、turns の配列: character_id・time・sense・want・range・"
                    "witness_ids・seen_as・said)で")
    add.add_argument("--episode", type=int, required=True)
    add.add_argument("--turns", help="JSON のファイル。- なら標準入力から読む")
    add.add_argument("--character", type=int, help="手番一つを引数で足すときの、動く人物の id")
    add.add_argument("--sense", help="その人物にだけ見える・聞こえること")
    add.add_argument("--want", nargs=2, action="append", metavar=("TYPE", "VALUE"),
                     help="プロットから来た、この手番でする行動(action)・言う中身(speech)。重ねてよい")
    add.add_argument("--range", help="返す範囲(「この場での一手」「返事まで」)")
    add.add_argument("--seen-as", help="知り合いでない見聞きする人物から見た、動く人物の見た目の呼び名")
    add.add_argument("--witness", help="見聞きする人物の id をカンマで並べる。誰にも見せないなら空の文字列")
    add.add_argument("--time", help="手番(手番が無ければ語り)の作中の時刻")
    add.add_argument("--narration", help="手番の前に足す語り")

    add_ideas = commands.add_parser(
        "add-ideas", help="場面に出した新しい語をアイデアと照らし、当たらなければ候補として足す(JSON の配列: keyword・description・kind)")
    add_ideas.add_argument("--episode", type=int, required=True)
    add_ideas.add_argument("--ideas", required=True, help="JSON のファイル。- なら標準入力から読む")

    read = commands.add_parser("read", help="セッションの行(一手の内心・狙いまで)を読む。一手の無い人物の行は、まだ埋まっていない手番")
    read.add_argument("--episode", type=int, required=True)
    read.add_argument("--after", type=int, help="この行の id より後だけを読む")

    wants = commands.add_parser("wants", help="要求に書いたプロットの行動・言う中身ごとの、人物の答え(どおり・言い換えた・変えた・しなかった)")
    wants.add_argument("--episode", type=int, required=True)

    speech = commands.add_parser("speech-check", help="人物役のセリフのうち、本文に字句のまま無いものを挙げる(手番のファイルを消す前に)")
    speech.add_argument("--episode", type=int, required=True)
    speech.add_argument("--text", required=True, help="本文のファイル")

    clear = commands.add_parser(
        "clear", help="話のセッションの行をすべて消す(手番を演じ直す前と、掛け合いを終えたときに)。消した行・手番の数と、手番のあった人物を返す")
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
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if len(text) > FILE_CHARS:
        text = json.dumps(write_file(result, _out_name(args), text_form=args.command == "knowledge"), ensure_ascii=False, indent=2)
    print(text)


def run(args: argparse.Namespace) -> Any:
    match args.command:
        case "knowledge":
            return knowledge(args)
        case "close":
            return close(args)
        case "apply":
            return apply(SessionStore(args.episode))
        case "ideas":
            return call("character.read_known_ideas.ReadKnownIdeas", {
                "character_id": args.character, "words": args.word, **_knowing(args.episode, args.character, args.time)})
        case "played":
            return SessionStore(args.episode).played(args.character)
        case "turn":
            return read_turn(SessionStore(args.episode), args.character, _TURN_OPEN_SECONDS)
        case "answer":
            _, reply = SessionStore(args.episode).answer(
                args.record, [{"type": kind, "value": text} for kind, text in args.beat], args.aim,
                [{"status": verdict[0], "reason": " ".join(verdict[1:]) or None} for verdict in args.verdict or []])
            return {"reply": reply}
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
            return [_added(record, cast) for record in added]
        case "add-ideas":
            return call("episode_session.add_ideas.AddIdeas", {"episode_id": args.episode, "ideas": _read_json(args.ideas)})
        case "read":
            session = SessionStore(args.episode).load()
            return [_row(record, session.cast) for record in session.records if args.after is None or record.id > args.after]
        case "wants":
            return SessionStore(args.episode).wants()
        case "speech-check":
            return speech_check(SessionStore(args.episode), args.text)
        case "clear":
            store = SessionStore(args.episode)
            dropped = store.clear(args.from_record)
            cast = store.load().cast
            turns = [record for record in dropped if record.character_id is not None]
            return {"episode_id": args.episode, "deleted": len(dropped), "turns": len(turns),
                    "characters": list(dict.fromkeys(_name(record, cast) for record in turns))}
    raise ValueError(f"知らないコマンド: {args.command}")


if __name__ == "__main__":
    main()
