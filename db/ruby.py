"""本文の中のルビの書き方。小説家になろう・カクヨム・青空文庫と同じ `｜親文字《ルビ》` で書く(縦棒は半角の `|` でもよい)。
親文字が漢字だけなら縦棒を省ける(`影堂《えいどう》`)。

ここでは書き方だけを決める。どの語に付けるかは `data_access_logic/episode/ruby.py`、画面の表示は `gui/web/lib/ruby.ts`(同じ書き方で読む)。
"""
from __future__ import annotations

import re

# 正規表現の [] の中に置く
KANJI = "々〆ヶ\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff"
# 縦棒のある方を先に当てる。親文字・ルビは一行の中で閉じ、ほかの記号をまたがない
RUBY = re.compile(rf"[｜|](?P<base>[^｜|《》\n]+)《(?P<ruby>[^《》\n]+)》|(?P<kanji>[{KANJI}]+)《(?P<kanji_ruby>[^《》\n]+)》")


def ruby_text(base: str, ruby: str) -> str:
    return f"｜{base}《{ruby}》"


def without_ruby(text: str) -> str:
    """ルビの印とルビを落とし、親文字だけを残した文。"""
    return RUBY.sub(lambda match: match["base"] or match["kanji"], text)
