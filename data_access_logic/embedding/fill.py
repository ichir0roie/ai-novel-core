#!/usr/bin/env python3
"""語でアイデアを探す・似たプロットを探す db の入口に、問いのベクトルを足してから呼ぶ(呼ぶ口の `gui/api/interface.call`・`web_session/flows.run`)。

入口は db だけの入口のまま(画面からも呼べる)にし、ベクトルは呼ぶ側が作る。アイデアの入口は `QUERY_DRAFTS` に語の引数の名前を、
プロットの入口は `QUERY_TEXT` に文の引数の名前を持つ。
Claude はベクトルを渡さず語・文だけを渡し、ここで古い埋め込みを作り直してから埋め込む。画面は SSR が作って渡す。
埋め込みを作れない所(API の Lambda)と、もう渡されているときは何もしない。
"""
from __future__ import annotations

from typing import Any

from data_access_logic.entrypoint import Entrypoint
from data_access_logic.idea.models import IdeaDraft


def with_query_vectors(cls: type[Entrypoint], args: dict[str, Any]) -> dict[str, Any]:
    drafts_arg, text_arg = getattr(cls, "QUERY_DRAFTS", None), getattr(cls, "QUERY_TEXT", None)
    if args.get("query_vectors") is not None or (text_arg is None and (drafts_arg is None or not args.get(drafts_arg))):
        return args
    from data_access_logic.embedder import current

    if current() is None:
        return args
    from data_access_logic.flows.embedding import plot_query_vectors, query_vectors

    vectors = (plot_query_vectors(args.get(text_arg)) if text_arg is not None
               else query_vectors([IdeaDraft.model_validate(draft) for draft in args[drafts_arg]]))
    return args if vectors is None else {**args, "query_vectors": vectors.model_dump()}
