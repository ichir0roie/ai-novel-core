"""章の本文のある話を、縦書きの EPUB 3 にまとめる。画面(作品のページの EPUB)が、電子書籍リーダーでの読み直しに使う。"""
from __future__ import annotations

import io
import re
import uuid
import zipfile
from datetime import UTC
from html import escape

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from data_access_logic.query import common_query
from db.ruby import RUBY
from db.schema import Episode, Plot, Story

_CONTAINER = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
_STYLE = """html { writing-mode: vertical-rl; -epub-writing-mode: vertical-rl; -webkit-writing-mode: vertical-rl; }
body { line-height: 1.8; }
h1 { font-size: 1.2em; margin: 0 1em 0 2em; }
p { margin: 0; text-indent: 0; }
"""
# XML 1.0 に置けない制御文字。一字でもあると、リーダーがその話を開けない
_NOT_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def story_epub(s: Session, story_id: int) -> bytes:
    """作品とその子孫の話を時刻の順に並べた EPUB。"""
    story = common_query.get_row(s, Story, story_id)
    episodes = s.execute(
        select(Episode.id, Plot.name, Episode.main_text).join(Plot, Episode.plot_id == Plot.id)
        .where(Plot.story_id.in_(common_query.descendant_story_ids(s, story_id)), Episode.letters > 0)
        .order_by(Plot.start.asc().nulls_last(), Episode.id)).all()
    if not episodes:
        raise ValueError("本文のある話が無い")
    modified = s.scalar(select(func.max(Episode.updated_at)).where(Episode.id.in_([episode.id for episode in episodes])))
    assert modified is not None
    return _packed(
        story.name, uuid.uuid5(uuid.NAMESPACE_URL, f"novel-story-{story_id}"), modified.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        [(f"ep{episode.id}.xhtml", episode.name, episode.main_text) for episode in episodes])


def _packed(title: str, identifier: uuid.UUID, modified: str, chapters: list[tuple[str, str, str]]) -> bytes:
    items = "\n".join(f'<item id="c{i}" href="{name}" media-type="application/xhtml+xml"/>' for i, (name, _, _) in enumerate(chapters))
    spine = "\n".join(f'<itemref idref="c{i}"/>' for i in range(len(chapters)))
    links = "\n".join(f'<li><a href="{name}">{_text(heading)}</a></li>' for name, heading, _ in chapters)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        # mimetype は先頭に、圧縮せずに置く決まり(OCF)
        archive.writestr("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        archive.writestr("META-INF/container.xml", _CONTAINER)
        archive.writestr("OEBPS/style.css", _STYLE)
        archive.writestr("OEBPS/nav.xhtml", _page(title, f'<nav epub:type="toc"><h1>{_text(title)}</h1><ol>{links}</ol></nav>'))
        archive.writestr("OEBPS/content.opf", f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id" xml:lang="ja">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="id">urn:uuid:{identifier}</dc:identifier>
<dc:title>{_text(title)}</dc:title>
<dc:language>ja</dc:language>
<meta property="dcterms:modified">{modified}</meta>
</metadata>
<manifest>
<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
<item id="style" href="style.css" media-type="text/css"/>
{items}
</manifest>
<spine page-progression-direction="rtl">
{spine}
</spine>
</package>""")
        for name, heading, text in chapters:
            archive.writestr(f"OEBPS/{name}", _page(heading, f"<h1>{_text(heading)}</h1>\n{_paragraphs(text)}"))
    return buffer.getvalue()


def _page(title: str, body: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ja" lang="ja">
<head><meta charset="UTF-8"/><title>{_text(title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>
<body>
{body}
</body>
</html>"""


def _text(text: str) -> str:
    return escape(_NOT_XML.sub("", text))


def _paragraphs(text: str) -> str:
    return "\n".join(f"<p>{_with_ruby(line)}</p>" if line.strip() else "<p><br/></p>" for line in text.splitlines())


def _with_ruby(line: str) -> str:
    parts = []
    at = 0
    for match in RUBY.finditer(line):
        base, ruby = match["base"] or match["kanji"], match["ruby"] or match["kanji_ruby"]
        parts.append(f"{_text(line[at:match.start()])}<ruby>{_text(base)}<rt>{_text(ruby)}</rt></ruby>")
        at = match.end()
    return "".join(parts) + _text(line[at:])
