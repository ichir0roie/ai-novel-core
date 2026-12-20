#!/usr/bin/env python3
"""AI に書かせる文の指示(db の `style_preference` と、作品・話の `instruction`)を、使う所の範囲に合わせて読む。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.query import common_query
from db.schema import Episode, Story, StylePreference, StyleScope


def _scope_text(s: Session, scope: StyleScope) -> str:
    return s.scalar(select(StylePreference.text).where(StylePreference.scope == scope.value)) or ""


def _story_texts(s: Session, story_id: int | None) -> list[str]:
    story_path = common_query.story_path_ids(s, story_id) if story_id is not None else []
    stories = {story.id: story.instruction for story in s.scalars(select(Story).where(Story.id.in_(story_path)))}
    return [stories.get(each, "") for each in story_path]


# 作品の指示を足す範囲。作品の指示には本文の決まりだけでなく、世界の方針(人物がどこまで暴力をふるうかなど)も置くので、
# 本文のほか、人物の言動を書く人物役・場面の結果を決める語り部・出来事を書く所にも効かせる
_STORY_SCOPES = frozenset({StyleScope.EPISODE, StyleScope.ACTING, StyleScope.NARRATOR, StyleScope.EVENT})


def writing_style(s: Session, scope: StyleScope = StyleScope.ALL, story_id: int | None = None,
                  episode_id: int | None = None, with_common: bool = True) -> str:
    """使う所の範囲 `scope` に効く指示を、全体の行 → その範囲の行 の順につなぐ。空の指示は足さない。
    作品の指示(祖先の作品から順に)は、本文・人物役・語り部・出来事の範囲に、全体の行 → 作品の指示 → その範囲の行 の順で足す。
    `story_id` が無ければ、`episode_id` の話の作品を使う。
    推敲の記録と話の指示は本文の決まりなので、本文の範囲だけに、全体の行 → 作品の指示 → 本文の行 → 推敲の行 → 話の指示 の順で足す。"""
    episode = scope == StyleScope.EPISODE
    with_story = scope in _STORY_SCOPES
    if with_story and story_id is None and episode_id is not None:
        story_id = s.scalar(select(Episode.story_id).where(Episode.id == episode_id))
    parts = [
        _scope_text(s, StyleScope.ALL) if with_common else "",
        *(_story_texts(s, story_id) if with_story else []),
        _scope_text(s, scope) if scope != StyleScope.ALL else "",
        _scope_text(s, StyleScope.REVISION) if episode else "",
        (s.scalar(select(Episode.instruction).where(Episode.id == episode_id)) or "")
        if episode and episode_id is not None else "",
    ]
    return "\n\n".join(part.strip() for part in parts if part.strip())


def episode_style(s: Session, story_id: int | None = None, episode_id: int | None = None) -> str:
    return writing_style(s, StyleScope.EPISODE, story_id, episode_id)
