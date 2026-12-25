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


_HAS_KANJI = re.compile(rf"[{KANJI}]")


def has_kanji(text: str) -> bool:
    return _HAS_KANJI.search(text) is not None


def ruby_text(base: str, ruby: str) -> str:
    return f"｜{base}《{ruby}》"


def without_ruby(text: str) -> str:
    """ルビの印とルビを落とし、親文字だけを残した文。"""
    return RUBY.sub(lambda match: match["base"] or match["kanji"], text)


def shortened_ruby(text: str, limit: int) -> str:
    """ルビを `limit` 字で切った文。親文字が `limit` 字を超える所は、親文字を切れないのでルビを落とす。"""
    return RUBY.sub(lambda match: _shortened(match, limit), text)


def without_added_ruby(text: str, rubied: str, main_text: str, limit: int) -> str:
    """なろうから読んだ文(`rubied` を `shortened_ruby` に通して投稿したもの。手で直されていてもよい)から、機械的に付けたルビを外す。
    `main_text` に作者が書いたルビは、短くする前の形に戻す。"""
    at = 0
    for match in RUBY.finditer(rubied):
        shortened = _shortened(match, limit)
        found = text.find(shortened, at)
        if found < 0:
            continue
        original = match[0] if match[0] in main_text else match["base"] or match["kanji"]
        text = text[:found] + original + text[found + len(shortened):]
        at = found + len(original)
    return text


def _shortened(match: re.Match[str], limit: int) -> str:
    base, ruby = match["base"] or match["kanji"], match["ruby"] or match["kanji_ruby"]
    if len(base) > limit:
        return base
    return match[0] if len(ruby) <= limit else ruby_text(base, ruby[:limit])
