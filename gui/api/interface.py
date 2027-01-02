#!/usr/bin/env python3
"""`data_access_logic/<領域>/` の入口を、API(`POST /api/interface/{id}`)と web のセッション(`web_session/flows.py`)から呼ぶ。

入口は id(`data_access_logic/readme.md` の表と同じ「領域.ファイル.クラス」)を下の固定の一覧に書き、呼ばれた入口のモジュールだけを
その時に import する。起動のときに入口を全部読み込まない(Lambda のコールドスタートで、全部の import を待たせない)。
入口を足したら id を一覧に足す。db だけの入口は `DB_ENTRANCES`、`claude -p` を回すもの(確定のあとに AI を回す `run()` を
持つ入口、AI を受け取る入口)は `CLAUDE_ENTRANCES`。足し忘れ・振り分けの誤りは `tests/api/test_static.py` が落とす。
`CLAUDE_ENTRANCES` は API からは呼ばせない(Claude のセッションが、手元は `show()`、web は `web_session/flows.py` で呼ぶ)。
"""
from __future__ import annotations

import importlib
from functools import cache
from typing import Any

from data_access_logic.entrance_args import built
from data_access_logic.entrypoint import Entrypoint, UnknownRecordError

DB_ENTRANCES = frozenset({
    "batch.run_batch.RunBatch",
    "character.add_knower.AddKnower",
    "character.append_history.AppendCharacterHistory",
    "character.append_parameter.AppendCharacterParameter",
    "character.append_relation_history.AppendRelationHistory",
    "character.append_routine.AppendCharacterRoutine",
    "character.append_skill_history.AppendSkillHistory",
    "character.commit_character.CommitCharacter",
    "character.commit_character_location.CommitCharacterLocation",
    "character.commit_character_motivation.CommitCharacterMotivation",
    "character.commit_character_nuance.CommitCharacterNuance",
    "character.commit_character_relation.CommitCharacterRelation",
    "character.commit_character_skill.CommitCharacterSkill",
    "character.create_random_character.CreateRandomCharacter",
    "character.delete_character.DeleteCharacter",
    "character.delete_character_location.DeleteCharacterLocation",
    "character.delete_character_motivation.DeleteCharacterMotivation",
    "character.delete_character_nuance.DeleteCharacterNuance",
    "character.delete_character_relation.DeleteCharacterRelation",
    "character.delete_character_skill.DeleteCharacterSkill",
    "character.delete_history.DeleteCharacterHistory",
    "character.delete_parameter.DeleteCharacterParameter",
    "character.delete_relation_history.DeleteRelationHistory",
    "character.delete_routine.DeleteCharacterRoutine",
    "character.delete_skill_history.DeleteSkillHistory",
    "character.find_base_characters.FindBaseCharacters",
    "character.list_character_motivations.ListCharacterMotivations",
    "character.list_character_nuances.ListCharacterNuances",
    "character.list_character_relations.ListCharacterRelations",
    "character.list_characters.ListCharacters",
    "character.move_characters.MoveCharacters",
    "character.read_appearance.ReadAppearance",
    "character.read_character.ReadCharacter",
    "character.read_knowable_rows.ReadKnowableRows",
    "character.read_knowledge.ReadKnowledge",
    "character.read_known_ideas.ReadKnownIdeas",
    "character.read_known_rows.ReadKnownRows",
    "character.read_surroundings.ReadSurroundings",
    "character.update_character.UpdateCharacter",
    "character.update_character_location.UpdateCharacterLocation",
    "character.update_character_motivation.UpdateCharacterMotivation",
    "character.update_character_nuance.UpdateCharacterNuance",
    "character.update_character_relation.UpdateCharacterRelation",
    "character.update_character_skill.UpdateCharacterSkill",
    "character.update_history.UpdateCharacterHistory",
    "character.update_knowledge.UpdateKnowledge",
    "character.update_parameter.UpdateCharacterParameter",
    "character.update_relation_history.UpdateRelationHistory",
    "character.update_routine.UpdateCharacterRoutine",
    "character.update_skill_history.UpdateSkillHistory",
    "custom_stamp.commit_custom_stamp.CommitCustomStamp",
    "custom_stamp.update_custom_stamp.UpdateCustomStamp",
    "episode.apply_outcomes.ApplyOutcomes",
    "episode.clear_outcomes.ClearOutcomes",
    "episode.add_ruby.AddRuby",
    "episode.commit_episode.CommitEpisode",
    "episode.delete_episode.DeleteEpisode",
    "episode.find_repeated_phrases.FindRepeatedPhrases",
    "episode.link_episode_events.LinkEpisodeEvents",
    "episode.read_cast_episodes.ReadCastEpisodes",
    "episode.read_episode_casting.ReadEpisodeCasting",
    "episode.read_episode_events.ReadEpisodeEvents",
    "episode.read_episode_text_diffs.ReadEpisodeTextDiffs",
    "episode.read_episode_text_history.ReadEpisodeTextHistory",
    "episode.read_episode_texts.ReadEpisodeTexts",
    "episode.read_episodes.ReadEpisodes",
    "episode.read_outcomes.ReadOutcomes",
    "episode.revise_episode.ReviseEpisode",
    "episode.unlink_episode_events.UnlinkEpisodeEvents",
    "episode.update_episode_summary.UpdateEpisodeSummary",
    "episode_session.add_ideas.AddIdeas",
    "episode_session.read_stage.ReadStage",
    "event.create_random_event.CreateRandomEvent",
    "event.delete_event.DeleteEvent",
    "event.link_event_characters.LinkEventCharacters",
    "event.list_events.ListEvents",
    "event.read_events.ReadEvents",
    "event.unlink_event_characters.UnlinkEventCharacters",
    "event_seed.update_event_seed.UpdateEventSeed",
    "expansion.delete_day.DeleteDay",
    "expansion.finish_expansion.FinishExpansion",
    "expansion.list_expansions.ListExpansions",
    "expansion.read_expansion.ReadExpansion",
    "expansion.start_expansion.StartExpansion",
    "foreshadowing.commit_foreshadowing.CommitForeshadowing",
    "foreshadowing.delete_foreshadowing.DeleteForeshadowing",
    "foreshadowing.list_foreshadowings.ListForeshadowings",
    "foreshadowing.update_foreshadowing.UpdateForeshadowing",
    "idea.append_history.AppendIdeaHistory",
    "idea.commit_idea.CommitIdea",
    "idea.delete_history.DeleteIdeaHistory",
    "idea.delete_idea.DeleteIdea",
    "idea.merge_idea.MergeIdea",
    "idea.resolve_ideas.ResolveIdeas",
    "idea.search_ideas.SearchIdeas",
    "idea.update_history.UpdateIdeaHistory",
    "idea.update_idea.UpdateIdea",
    "location.append_history.AppendLocationHistory",
    "location.commit_location.CommitLocation",
    "location.create_random_location.CreateRandomLocation",
    "location.delete_history.DeleteLocationHistory",
    "location.delete_location.DeleteLocation",
    "location.list_locations.ListLocations",
    "location.list_neighbors.ListNeighbors",
    "location.update_history.UpdateLocationHistory",
    "location.update_location.UpdateLocation",
    "meme.commit_meme.CommitMeme",
    "meme.delete_meme.DeleteMeme",
    "meme.draw_memes.DrawMemes",
    "meme.update_meme.UpdateMeme",
    "oracle.update_oracle.UpdateOracle",
    "plot.commit_plot.CommitPlot",
    "plot.delete_plot.DeletePlot",
    "plot.link_plot.LinkPlot",
    "plot.read_plot_text_history.ReadPlotTextHistory",
    "plot.read_plots.ReadPlots",
    "plot.search_similar_plots.SearchSimilarPlots",
    "plot.unlink_plot.UnlinkPlot",
    "review.list_pending_reviews.ListPendingReviews",
    "social_group.append_history.AppendSocialGroupHistory",
    "social_group.append_member_history.AppendSocialGroupMemberHistory",
    "social_group.append_member_term.AppendSocialGroupMemberTerm",
    "social_group.append_norm_character.AppendSocialGroupNormCharacter",
    "social_group.append_parent.AppendSocialGroupParent",
    "social_group.commit_social_group.CommitSocialGroup",
    "social_group.commit_social_group_member.CommitSocialGroupMember",
    "social_group.commit_social_group_norm.CommitSocialGroupNorm",
    "social_group.commit_social_group_tie.CommitSocialGroupTie",
    "social_group.commit_social_group_view.CommitSocialGroupView",
    "social_group.delete_history.DeleteSocialGroupHistory",
    "social_group.delete_member_history.DeleteSocialGroupMemberHistory",
    "social_group.delete_member_term.DeleteSocialGroupMemberTerm",
    "social_group.delete_norm_character.DeleteSocialGroupNormCharacter",
    "social_group.delete_parent.DeleteSocialGroupParent",
    "social_group.delete_social_group.DeleteSocialGroup",
    "social_group.delete_social_group_member.DeleteSocialGroupMember",
    "social_group.delete_social_group_norm.DeleteSocialGroupNorm",
    "social_group.delete_social_group_tie.DeleteSocialGroupTie",
    "social_group.delete_social_group_view.DeleteSocialGroupView",
    "social_group.list_social_groups.ListSocialGroups",
    "social_group.update_history.UpdateSocialGroupHistory",
    "social_group.update_member_history.UpdateSocialGroupMemberHistory",
    "social_group.update_member_term.UpdateSocialGroupMemberTerm",
    "social_group.update_norm_character.UpdateSocialGroupNormCharacter",
    "social_group.update_parent.UpdateSocialGroupParent",
    "social_group.update_social_group.UpdateSocialGroup",
    "social_group.update_social_group_member.UpdateSocialGroupMember",
    "social_group.update_social_group_norm.UpdateSocialGroupNorm",
    "social_group.update_social_group_tie.UpdateSocialGroupTie",
    "social_group.update_social_group_view.UpdateSocialGroupView",
    "story.commit_story.CommitStory",
    "story.delete_story.DeleteStory",
    "story.list_stories.ListStories",
    "story.place_in_story.PlaceInStory",
    "story.read_brief.ReadBrief",
    "story.read_cast.ReadCast",
    "story.read_scope.ReadScope",
    "story.start_story.StartStory",
    "story.update_story.UpdateStory",
    "style_preference.commit_style_preference.CommitStylePreference",
    "style_preference.read_writing_style.ReadWritingStyle",
    "style_preference.update_style_preference.UpdateStylePreference",
    "world.check_timeline.CheckTimeline",
    "world.search_world.SearchWorld",
})

CLAUDE_ENTRANCES = frozenset({
    "character.generate_character.GenerateCharacter",
    "character.generate_characters.GenerateCharacters",
    "embedding.refresh_embeddings.RefreshEmbeddings",
    "episode.read_episode_brief.ReadEpisodeBrief",
    "episode.summarize_episodes.SummarizeEpisodes",
    "event.commit_event.CommitEvent",
    "event.generate_event.GenerateEvent",
    "event.update_event.UpdateEvent",
    "event_seed.extract_event_seeds.ExtractEventSeeds",
    "expansion.draft_routines.DraftRoutines",
    "expansion.simulate_day.SimulateDay",
    "fact_check.check_facts.CheckFacts",
    "knowledge.resolve_knowledge.ResolveKnowledge",
    "meme.refresh_generated_content.RefreshGeneratedContent",
    "oracle.commit_oracle.CommitOracle",
})


class ClaudeEntranceForbidden(PermissionError):
    pass


@cache
def entrance_class(entrance_id: str) -> type[Entrypoint]:
    if entrance_id not in DB_ENTRANCES and entrance_id not in CLAUDE_ENTRANCES:
        raise UnknownRecordError(f"入口が無い: {entrance_id}")
    module_name, _, class_name = entrance_id.rpartition(".")
    return getattr(importlib.import_module(f"data_access_logic.{module_name}"), class_name)


def db_entrance_class(entrance_id: str) -> type[Entrypoint]:
    """API から呼べる入口(claude を叩かないもの)。"""
    if entrance_id in CLAUDE_ENTRANCES:
        raise ClaudeEntranceForbidden(
            f"{entrance_id} は claude コマンドを叩くので API からは呼べない。Claude のセッションから呼ぶ"
            "(手元は `show()`、web のセッションは `web_session/flows.py`)")
    return entrance_class(entrance_id)


def call(cls: type[Entrypoint], args: dict[str, Any], fallback_story_id: int | None = None) -> Any:
    """JSON で来た引数で入口を組み立てて `run()` を呼ぶ(dump 済みの結果)。引数の時刻は、引数から決めた暦(持ち主の行の暦か、作品の暦)で読む
    (`data_access_logic/story/scope.py`)。"""
    from data_access_logic.embedding.fill import with_query_vectors
    from data_access_logic.story.scope import HISTORY_MODELS, args_scope

    module = cls.__module__.removeprefix("data_access_logic.")
    with args_scope(args if cls.STORY_FROM_ARGS else {}, fallback_story_id, HISTORY_MODELS.get(module)):
        args = with_query_vectors(cls, args)
        return built(cls, args).run()
