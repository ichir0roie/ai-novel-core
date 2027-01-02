#!/usr/bin/env python3
"""話を書く前と確定したあとの、人物役と語り部のコマンド。手元でも web のセッションでも同じコマンドで扱う。

材料を読む・語を引く入口は、手元は直に回し、web のセッション(`CLAUDE_CODE_REMOTE=true`)は API の入口を呼ぶ。
確定した本文から書いた差分は、db に入れるまで手元のファイル(`data_access_logic/episode_session/store.py`)に持つ。
長い結果は標準出力に出さずファイルに書き、そのパスを出す(Read で最後まで読む)。

    人物役: knowledge / ideas
    語り部: stage(場面の材料を読み、差分の置き場を空から作る)/ add-ideas /
            resolve-knowledge(話・プロットに出てきたアイデアの呼び名・場所の来歴を、知った登場人物の知る相手に足す)/
            close(確定した本文からの、登場人物みなの差分。--outcome を省けば、欄の説明・書き方・書き換える前からの行)/
            apply(差分を db に入れる)

    .venv/bin/python -m tool.episode_session knowledge --episode 102 --character 1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from ai.instructions.materials import CLOSE_GUIDE, SUMMARY_GUIDE
from data_access_logic.episode_session.store import ROOT, SessionStore
from data_access_logic.logs import configure_logging


# 長い Bash の結果は Claude Code が頭だけを見せてファイルに逃がし、人物役は逃がされた先を読み落としたまま演じた
# (知り合いを知らない人として返した)。逃がされる長さ(約 3 万字)より十分短い所で切り、それより長い結果はファイルに書いて
# Read で読ませる。短い結果まで Read を挟まない
FILE_CHARS = 4000
OUT_DIR = ROOT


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


def stage(store: SessionStore) -> Any:
    """語り部の材料を db から読み、登場人物を差分の置き場に写す(前の回の差分は消える)。"""
    result = call("episode_session.read_stage.ReadStage", {"episode_id": store.episode_id})
    store.start({member["人物id"]: member["名前"] for member in result["登場人物"]})
    return result


def apply(store: SessionStore, allow_existing: bool = False) -> Any:
    """差分・モチベーションの増減を、AI を挟まずに入れる。差分を書いていない人物がいれば、入れずに断る。もう入れたあとは入口が断る。"""
    session = store.load()
    outcomes, motivations = store.written()
    closed = {outcome["character_id"] for outcome in outcomes}
    unclosed = [name for id_, name in session.cast.items() if id_ not in closed]
    if unclosed:
        raise ValueError(f"差分を書いていない人物: {'・'.join(unclosed)}。先に close で書く")
    return call("episode.apply_outcomes.ApplyOutcomes", {
        "episode_id": store.episode_id, "outcomes": outcomes, "motivations": motivations, "allow_existing": allow_existing})


def close(args: argparse.Namespace) -> Any:
    """`--outcome` があれば、登場人物みなの差分を書く(- なら標準入力の JSON。人物の名前 → 差分)。無ければ、差分の欄と要約の書き方の説明と、
    来歴・関係の書き方(全体の行は、来歴の頭にだけ付ける)と、差分で書き換える前からの行を返す。"""
    store = SessionStore(args.episode)
    cast = store.load().cast
    if args.outcome is None:
        return {"差分の欄": CLOSE_GUIDE,
                "要約の書き方": SUMMARY_GUIDE,
                **{f"{scope}の書き方": call(
                    "style_preference.read_writing_style.ReadWritingStyle",
                    {"writing_style": {"scope": scope, "with_common": scope == "来歴"}})["text"] for scope in ("来歴", "関係")},
                "登場人物": {name: _rows_to_change(args.episode, id_, set(cast.values())) for id_, name in cast.items()}}
    try:
        outcomes = json.loads(sys.stdin.read() if args.outcome == "-" else args.outcome)
    except json.JSONDecodeError as error:
        raise ValueError(f"--outcome が JSON でない: {error}") from error
    if set(outcomes) != set(cast.values()):
        raise ValueError(f"登場人物みなの差分を、名前ごとに渡す(変わったことの無い人物は {{}})。登場人物: {'・'.join(cast.values())}")
    for id_, name in cast.items():
        try:
            store.close(id_, outcomes[name])
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
    return {"書いた": list(cast.values())}


def _rows_to_change(episode_id: int, character_id: int, cast_names: set[str]) -> dict[str, Any]:
    """差分で書き換える前からの行だけ。人物のデータを丸ごと読むと一人 1〜8 万字になるので、来歴と知っていることは落とす
    (嘘になった来歴は、丸ごと読む `carry-check` が挙げる)。"""
    known = call("character.read_knowledge.ReadKnowledge", {"character_id": character_id, "episode_id": episode_id})
    own = known["自分"]
    return {**{key: own[key] for key in ("装い", "外見", "癖(場面ごとの振る舞い)", "モチベーション(強い順)")},
            "関係": [relation for relation in known["関係"]
                    if relation["誰から"] == own["名前"] and relation["誰へ"] in cast_names]}


def knowledge(args: argparse.Namespace) -> dict[str, Any]:
    """人物の知ることのできるデータ。対話役の起動のときは、書き方(`--with-style`)も一緒に入れ、読むのを一度で済ませる。"""
    result = call("character.read_knowledge.ReadKnowledge",
                  {"character_id": args.character, **_moment(args)})
    if args.with_style:
        # `db.schema` は import すると db を決めるので(web のセッションは db に繋がない)、範囲の値をそのまま渡す
        result["書き方"] = call("style_preference.read_writing_style.ReadWritingStyle",
                              {"writing_style": {"scope": "人物役", "episode_id": args.episode}})["text"]
    return result


def _moment(args: argparse.Namespace) -> dict[str, Any]:
    """人物が知ることを読む話(その始まりの時刻)か、時刻。"""
    return {"time": args.time} if args.episode is None else {"episode_id": args.episode}


def _read_json(path: str) -> Any:
    """JSON をファイルか、- なら標準入力から読む。"""
    return json.loads(sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8"))


def _out_name(args: argparse.Namespace) -> str:
    """書き出すファイルの名。人物役は何人も同時に動くので、コマンドと話・人物で分ける。"""
    parts = [args.command] + [f"{key[0]}{getattr(args, key)}" for key in ("episode", "character")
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

    knowledge = commands.add_parser("knowledge", help="人物が、話の始まりの時刻(--time なら、その時刻)に知ることのできるデータを読む")
    ideas = commands.add_parser("ideas", help="番の知らせに出た語を、人物が知っているアイデアと、昔の関係から引く")
    for knowing in (knowledge, ideas):
        knowing.add_argument("--character", type=int, required=True)
        moment = knowing.add_mutually_exclusive_group(required=True)
        moment.add_argument("--episode", type=int)
        moment.add_argument("--time", help="話を渡さないときの時刻(スキル call-character で歳を言って呼ぶとき)")
    knowledge.add_argument("--with-style", action="store_true",
                           help="対話役の書き方(全体の行・話の作品の指示・人物役の範囲の行)も入れる。起動のときに")
    ideas.add_argument("--word", action="append", required=True, help="引く語。いくつも渡すなら --word を重ねる")

    close = commands.add_parser(
        "close", help="確定した本文から、登場人物みなの差分を書く。--outcome を省けば、差分の欄・要約の書き方・書き換える前からの行を返す")
    close.add_argument("--episode", type=int, required=True)
    close.add_argument("--outcome", help="人物の名前 → 差分の JSON。- なら標準入力から読む(ヒアドキュメントで渡す)")

    apply = commands.add_parser(
        "apply", help="close で書いた差分を db に入れる(AI を挟まない)")
    apply.add_argument("--episode", type=int, required=True)
    apply.add_argument("--allow-existing", action="store_true",
                       help="差分の時刻から始まる行がもうあっても入れる(断りに挙がった行が、この話の差分でないと確かめたときだけ)")

    resolve_knowledge = commands.add_parser(
        "resolve-knowledge", help="話かプロットに出てきたアイデアの呼び名・場所の来歴のうち、登場人物が知ったものを AI に挙げさせ、"
                                  "知る相手に足す")
    knowledge_scope = resolve_knowledge.add_mutually_exclusive_group(required=True)
    knowledge_scope.add_argument("--episode", type=int)
    knowledge_scope.add_argument("--plot", type=int)

    stage_command = commands.add_parser(
        "stage", help="語り部が読む材料(プロット・場所・登場人物の表層・知り合いの組・話の周りの出来事)を読み、"
                      "差分の置き場を空から作る")
    stage_command.add_argument("--episode", type=int, required=True)

    add_ideas = commands.add_parser(
        "add-ideas", help="場面に出した新しい語をアイデアと照らし、当たらなければ足す(JSON の配列: keyword・description・kind)")
    add_ideas.add_argument("--episode", type=int, required=True)
    add_ideas.add_argument("--ideas", required=True, help="JSON のファイル。- なら標準入力から読む")

    args = parser.parse_args()
    configure_logging()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        result = run(args)
    except ValueError as error:
        # 差分の断り(形の崩れ・登場人物でない相手など)は、語り部・人物役が読んで直せるよう一行で返す
        sys.exit(f"error: {error}")
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if len(text) > FILE_CHARS:
        text = json.dumps(write_file(result, _out_name(args), text_form=args.command in ("knowledge", "close")), ensure_ascii=False, indent=2)
    print(text)


def run(args: argparse.Namespace) -> Any:
    match args.command:
        case "knowledge":
            return knowledge(args)
        case "close":
            return close(args)
        case "apply":
            return apply(SessionStore(args.episode), args.allow_existing)
        case "ideas":
            return call("character.read_known_ideas.ReadKnownIdeas", {
                "character_id": args.character, "words": args.word, **_moment(args)})
        case "resolve-knowledge":
            return call_claude("knowledge.resolve_knowledge.ResolveKnowledge",
                               {"episode_id": args.episode} if args.episode is not None else {"plot_id": args.plot})
        case "stage":
            return stage(SessionStore(args.episode))
        case "add-ideas":
            return call("episode_session.add_ideas.AddIdeas", {"episode_id": args.episode, "ideas": _read_json(args.ideas)})
    raise ValueError(f"知らないコマンド: {args.command}")


if __name__ == "__main__":
    main()
