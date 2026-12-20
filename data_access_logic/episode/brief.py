#!/usr/bin/env python3
"""このセッションの Claude が話の本文を自分で書く・直すための材料(スキル `episode` / `revise-episode`)。

本文の材料は話に結んだ登場人物・場所から引くので、先に `episode_casting` を読み、Claude が話のプロットに `CommitPlot` で結んでから
`episode_brief` を読む。設定は話に結ばず、プロット・話のセッションの行・今の本文から AI が挙げた語で引く
(`brief_targets` → AI が語を挙げる → `episode_brief` を流れ `flows/episode.py` がつなぐ)。
"""
from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from data_access_logic.character.cast import (
    candidate_at, cast_of, casting_candidate_at, mentioned_of, secrets_at,
)
from data_access_logic.episode.caster import candidate_characters
from data_access_logic.episode.mentions import cast_characters, mentioned_in
from data_access_logic.episode.models import (
    BriefEpisode, BriefEventLink, CastEpisodesSerialized, CastingEpisode, EpisodeBriefSerialized, EpisodeCastingSerialized,
    StoryMaterial, UpperPlot,
)
from data_access_logic.episode.material import known_locations, load_episode, location_events
from data_access_logic.episode.event_links import links_select
from data_access_logic.episode.past import cast_appearances
from data_access_logic.idea.context import resolve_ideas
from data_access_logic.idea.models import IdeaDraft, QueryVectors
from data_access_logic.idea.whole import whole_ideas
from data_access_logic.location.reading import location_path_at
from data_access_logic.plot.chain import plot_chain
from data_access_logic.plot.timing import start_order
from data_access_logic.query import common_query
from data_access_logic.style_preference.extras import episode_style
from data_access_logic.material import Material
from db.schema import Character, Episode, EpisodeEvent, Event
from db.stamp import Stamp


def _episode(s: Session, episode_id: int) -> Episode:
    """登場人物が空でも読む(誰を出すかは、材料を読んだ Claude が決める)。"""
    episode = load_episode(s, episode_id)
    if episode.start is None:
        raise ValueError(f"話 id={episode_id} の時刻(start)が空。歳・直近の出来事を決められないので、先に時刻を入れる")
    return episode


def episode_casting(s: Session, episode_id: int) -> EpisodeCastingSerialized:
    """人物が関わった話は入れない(`cast_episodes` で読む)。候補は名前と人物像だけにする。"""
    episode = _episode(s, episode_id)
    main_episode = CastingEpisode.model_validate(episode)
    time = main_episode.start
    location_id = episode.location_id
    return EpisodeCastingSerialized(
        main_episode=main_episode,
        locations=common_query.location_path(s, location_id) if location_id is not None else [],
        child_locations=known_locations(s, location_id),
        cast=[candidate_at(character, time) for character in cast_characters(episode)],
        mentioned=[candidate_at(character, time) for character in mentioned_in(episode)],
        candidates=[casting_candidate_at(character, time) for character in candidate_characters(s, episode, time)],
    )


def cast_episodes(s: Session, episode_id: int, character_ids: list[int] | None) -> CastEpisodesSerialized:
    """人物たちがこの話より前に関わった直近の話。人物を渡さなければ、話の登場人物と名前だけ出る人物。"""
    episode = load_episode(s, episode_id)
    if character_ids is None:
        character_ids = [link.character_id for link in episode.plot_characters]
    for character_id in character_ids:
        common_query.get_row(s, Character, character_id)
    return CastEpisodesSerialized(appearances=cast_appearances(s, episode, character_ids))


class BriefTargets(Material):
    # 設定と照らす語を AI に挙げさせる元(`keywords_of`)。プロット・今の本文の、空でないもの。
    # 話のセッションの行は db に無いので、本文がまだ無ければ流れ(`flows/episode.py`)が手番のファイルから足す
    word_sources: list[str]
    start: Stamp
    written: bool


def brief_targets(s: Session, episode_id: int) -> BriefTargets:
    episode = _episode(s, episode_id)
    return BriefTargets(start=episode.start, written=bool(episode.main_text.strip()),
                        word_sources=[text for text in (episode.plot_text, episode.main_text) if text.strip()])


def episode_brief(s: Session, episode_id: int, keywords: list[IdeaDraft],
                  query_vectors: QueryVectors | None = None) -> EpisodeBriefSerialized:
    """出来事の要約は作り直さず、そのまま読む。`keywords` の語をアイデアと照らし、名前・呼び名に当たったものとその上位を
    設定に渡す(本文にだけ語の出るアイデアは、語の指す事柄と別物のことが多いので渡さない)。
    当たらなかった造語は候補として足し、設定に入れる(`resolve_ideas`)。"""
    episode = _episode(s, episode_id)
    main_episode = BriefEpisode.model_validate(episode)
    time = main_episode.start
    location_id = episode.location_id
    characters = cast_characters(episode)
    mentioned = mentioned_in(episode)
    context = resolve_ideas(s, keywords, location_id, time, names_only=True, query_vectors=query_vectors)
    idea_ids = [*(related.idea.id for related in context.related), *(candidate.id for candidate in context.candidates)]
    upper_plots = sorted(plot_chain(s, episode.plot_id, with_self=False), key=start_order)
    return EpisodeBriefSerialized(
        story=StoryMaterial.model_validate(episode.story),
        main_episode=main_episode,
        upper_plots=[UpperPlot.model_validate(plot) for plot in upper_plots],
        locations=location_path_at(s, location_id, time) if location_id is not None else [],
        cast=cast_of(s, characters, time),
        mentioned=mentioned_of(mentioned, time),
        secrets={character.id: secrets_at(s, character, time) for character in [*characters, *mentioned]},
        ideas=whole_ideas(s, idea_ids, location_id, time),
        location_events=location_events(s, location_id, time),
        event_links=[BriefEventLink.model_validate(link) for link in s.scalars(
            links_select(episode_id=episode.id).options(joinedload(EpisodeEvent.event).joinedload(Event.location))).all()],
        guide=episode_style(s, episode.story_id, episode.id),
    )
