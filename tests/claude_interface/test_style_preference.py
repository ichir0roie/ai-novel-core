"""文体の好み(`data_access_logic/style_preference/`)と、AI が書くすべての文に書き方を足す `ai_client.generate`。"""
import json
from unittest import mock
from uuid import uuid4

import pytest
from pydantic import BaseModel

from ai.claude_code import ai_client
from sqlalchemy import func, select

from data_access_logic.episode.commit_episode import CommitEpisode
from data_access_logic.episode.form import EpisodeCommitForm
from data_access_logic.plot.commit_plot import CommitPlot
from data_access_logic.plot.form import PlotForm
from data_access_logic.story.commit_story import CommitStory
from data_access_logic.story.form import StoryCreateForm, StoryUpdateForm
from data_access_logic.story.update_story import UpdateStory
from data_access_logic.style_preference.commit_style_preference import CommitStylePreference
from ai.instructions.materials import SAFETY_NOTE
from data_access_logic.style_preference.extras import episode_style
from data_access_logic.style_preference.form import StylePreferenceCreateForm, StylePreferenceUpdateForm, WritingStyleForm
from data_access_logic.style_preference.read_writing_style import ReadWritingStyle
from data_access_logic.style_preference.update_style_preference import UpdateStylePreference
from db import story_scope
from db.schema import Episode, StylePreference, StyleScope, get_env_session
from db.story_scope import Scope

# conftest がテストごとに `generate` をモックへ差し替えるので、差し替える前の本物を持っておく
_generate = ai_client.generate


def _text(name: str) -> str:
    return f"{name} {uuid4()}"


def _row(shown, name: str, scope: StyleScope) -> str:
    """範囲の行の末尾に足す(範囲ごとに一行)。"""
    text = _text(name)
    shown(CommitStylePreference(StylePreferenceCreateForm(text=text, scope=scope)))
    return text


def _story(shown, name: str, parent_story_id: int | None = None, instruction: str = "") -> int:
    return shown(CommitStory(StoryCreateForm(
        name=_text(name), parent_story_id=parent_story_id, instruction=instruction)))["id"]


def _story_instruction(shown, story_id: int, name: str) -> str:
    text = _text(name)
    shown(UpdateStory(StoryUpdateForm(id=story_id, instruction=text)))
    return text


def _move_episode(shown, episode_id: int, story_id: int) -> None:
    """話の作品は話のプロットの作品なので、プロットを移す。"""
    with get_env_session() as s:
        plot_id = s.get_one(Episode, episode_id).plot_id
    shown(CommitPlot(PlotForm(id=plot_id, story_id=story_id)))


def test_commit_style_preference_appends_to_the_row_of_its_scope(shown):
    first_text, second_text = _text("既定の好み"), _text("足した好み")
    first = shown(CommitStylePreference(StylePreferenceCreateForm(text=first_text)))
    second = shown(CommitStylePreference(StylePreferenceCreateForm(text=second_text)))

    assert first["scope"] == "本文"
    assert second["id"] == first["id"]
    assert second["text"].index(first_text) < second["text"].index(second_text)
    with get_env_session() as s:
        assert s.scalar(select(func.count()).select_from(StylePreference).where(StylePreference.scope == "本文")) == 1


def test_update_style_preference_refuses_scope_that_has_a_row(shown):
    _row(shown, "全体の好み", StyleScope.ALL)
    episode_row = shown(CommitStylePreference(StylePreferenceCreateForm(text=_text("本文の好み"))))

    with pytest.raises(ValueError):
        shown(UpdateStylePreference(StylePreferenceUpdateForm(id=episode_row["id"], scope=StyleScope.ALL)))


def test_episode_scope_adds_all_then_stories_then_scope_then_revisions_then_episode(shown, world):
    parent_story = world.story_id
    child_story = _story(shown, "子の作品", parent_story)
    other_story = _story(shown, "別の作品")
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)
    plot_only = _row(shown, "プロットの好み", StyleScope.PLOT)
    episode_only = _row(shown, "本文の好み", StyleScope.EPISODE)
    revisions = _row(shown, "推敲の記録", StyleScope.REVISION)
    in_child = _story_instruction(shown, child_story, "子の作品の指示")
    in_parent = _story_instruction(shown, parent_story, "親の作品の指示")
    in_other = _story_instruction(shown, other_story, "別の作品の指示")
    in_episode = _text("話の指示")
    shown(CommitEpisode(EpisodeCommitForm(id=world.episode_id, instruction=in_episode)))

    text = shown(ReadWritingStyle(WritingStyleForm(
        scope=StyleScope.EPISODE, story_id=child_story, episode_id=world.episode_id)))["text"]

    assert (text.index(everywhere) < text.index(in_parent) < text.index(in_child) < text.index(episode_only)
            < text.index(revisions) < text.index(in_episode))
    assert plot_only not in text
    assert in_other not in text


def test_critique_record_is_read_only_in_its_own_scope(shown, world):
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)
    critique = _row(shown, "講評の記録", StyleScope.CRITIQUE)

    for scope in StyleScope:
        if scope == StyleScope.CRITIQUE:
            continue
        text = shown(ReadWritingStyle(WritingStyleForm(
            scope=scope, story_id=world.story_id, episode_id=world.episode_id)))["text"]
        assert critique not in text, scope

    text = shown(ReadWritingStyle(WritingStyleForm(scope=StyleScope.CRITIQUE)))["text"]
    assert text.index(everywhere) < text.index(critique)


def test_other_scopes_have_neither_story_nor_episode_instructions(shown, world):
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)
    plot_only = _row(shown, "プロットの好み", StyleScope.PLOT)
    revisions = _row(shown, "推敲の記録", StyleScope.REVISION)
    in_story = _story_instruction(shown, world.story_id, "作品の指示")
    in_episode = _text("話の指示")
    shown(CommitEpisode(EpisodeCommitForm(id=world.episode_id, instruction=in_episode)))

    text = shown(ReadWritingStyle(WritingStyleForm(
        scope=StyleScope.PLOT, story_id=world.story_id, episode_id=world.episode_id)))["text"]

    assert text.index(everywhere) < text.index(plot_only)
    assert in_story not in text
    assert in_episode not in text
    assert revisions not in text


def test_acting_scope_adds_story_instructions_of_the_episode(shown, world):
    child_story = _story(shown, "子の作品", world.story_id)
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)
    acting = _row(shown, "人物役の好み", StyleScope.ACTING)
    episode_only = _row(shown, "本文の好み", StyleScope.EPISODE)
    in_parent = _story_instruction(shown, world.story_id, "親の作品の指示")
    in_child = _story_instruction(shown, child_story, "子の作品の指示")
    in_episode = _text("話の指示")
    _move_episode(shown, world.episode_id, child_story)
    shown(CommitEpisode(EpisodeCommitForm(id=world.episode_id, instruction=in_episode)))

    text = shown(ReadWritingStyle(WritingStyleForm(scope=StyleScope.ACTING, episode_id=world.episode_id)))["text"]
    without_episode = shown(ReadWritingStyle(WritingStyleForm(scope=StyleScope.ACTING)))["text"]

    # 章の作風をセリフに効かせるため、話の作品(と祖先)の指示を人物役の行の前に足す。話の指示と本文の行は足さない
    assert text.index(everywhere) < text.index(in_parent) < text.index(in_child) < text.index(acting)
    assert in_episode not in text
    assert episode_only not in text
    assert in_parent not in without_episode and acting in without_episode
    # 全体の行をもう読んだ人物役は、範囲の行だけを読める
    bare = shown(ReadWritingStyle(WritingStyleForm(scope=StyleScope.ACTING, with_common=False)))["text"]
    assert everywhere not in bare and acting in bare


@pytest.mark.parametrize("scope", [StyleScope.NARRATOR, StyleScope.EVENT])
def test_narrator_and_event_scopes_add_story_instructions(shown, world, scope):
    child_story = _story(shown, "子の作品", world.story_id)
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)
    own = _row(shown, "範囲の好み", scope)
    episode_only = _row(shown, "本文の好み", StyleScope.EPISODE)
    revisions = _row(shown, "推敲の記録", StyleScope.REVISION)
    in_parent = _story_instruction(shown, world.story_id, "親の作品の世界の方針")
    in_child = _story_instruction(shown, child_story, "子の作品の世界の方針")
    in_episode = _text("話の指示")
    _move_episode(shown, world.episode_id, child_story)
    shown(CommitEpisode(EpisodeCommitForm(id=world.episode_id, instruction=in_episode)))

    by_episode = shown(ReadWritingStyle(WritingStyleForm(scope=scope, episode_id=world.episode_id)))["text"]
    by_story = shown(ReadWritingStyle(WritingStyleForm(scope=scope, story_id=child_story)))["text"]
    without_story = shown(ReadWritingStyle(WritingStyleForm(scope=scope)))["text"]

    # 世界の方針を語り部・出来事にも効かせるため、全体の行 → 作品の指示(祖先から) → その範囲の行 の順に足す
    for text in (by_episode, by_story):
        assert text.index(everywhere) < text.index(in_parent) < text.index(in_child) < text.index(own)
        assert in_episode not in text
        assert episode_only not in text
        assert revisions not in text
    assert in_parent not in without_story and own in without_story


def test_episode_scope_reads_the_story_of_the_episode_without_story_id(shown, world):
    in_story = _story_instruction(shown, world.story_id, "作品の指示")
    episode_only = _row(shown, "本文の好み", StyleScope.EPISODE)

    text = shown(ReadWritingStyle(WritingStyleForm(scope=StyleScope.EPISODE, episode_id=world.episode_id)))["text"]

    assert text.index(in_story) < text.index(episode_only)


def test_writing_style_without_story_has_neither_story_nor_narrow_texts(shown, world):
    in_story = _story_instruction(shown, world.story_id, "作品の指示")
    plot_only = _row(shown, "プロットの好み", StyleScope.PLOT)
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)

    text = shown(ReadWritingStyle())["text"]

    assert everywhere in text
    assert in_story not in text
    assert plot_only not in text


def test_episode_style_adds_episode_rows(shown, world):
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)
    in_story = _story_instruction(shown, world.story_id, "作品の指示")
    episode_only = _row(shown, "本文の好み", StyleScope.EPISODE)
    plot_only = _row(shown, "プロットの好み", StyleScope.PLOT)

    with get_env_session() as s:
        text = episode_style(s, world.story_id)

    assert text.index(everywhere) < text.index(in_story) < text.index(episode_only)
    assert plot_only not in text
    assert "◇" not in text


class _Answer(BaseModel):
    answer: str


def test_generate_adds_writing_style_of_scope_to_system(shown, world):
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)
    in_story = _story_instruction(shown, world.story_id, "作品の指示")
    plot_only = _row(shown, "プロットの好み", StyleScope.PLOT)
    episode_only = _row(shown, "本文の好み", StyleScope.EPISODE)
    reply = ai_client._Reply(subtype="success", structured_output={"answer": "はい"})

    with mock.patch.object(ai_client, "_reply", return_value=reply) as replied:
        answer = _generate("問い", _Answer, system="生成ごとの指示", style_scope=StyleScope.PLOT)

    args = replied.call_args.args[1]
    system = args[args.index("--system-prompt") + 1]
    assert answer == _Answer(answer="はい")
    assert system.startswith(f"生成ごとの指示\n\n{SAFETY_NOTE}\n\n書く文の書き方:\n")
    assert system.index(everywhere) < system.index(plot_only)
    assert in_story not in system
    assert episode_only not in system
    assert json.loads(args[args.index("--json-schema") + 1]) == _Answer.model_json_schema()


@pytest.mark.parametrize("scope", [StyleScope.EVENT, StyleScope.ACTING])
def test_generate_adds_story_instructions_of_the_context_story(shown, world, scope):
    everywhere = _row(shown, "全体の好み", StyleScope.ALL)
    own = _row(shown, "範囲の好み", scope)
    in_story = _story_instruction(shown, world.story_id, "作品の世界の方針")
    reply = ai_client._Reply(subtype="success", structured_output={"answer": "はい"})

    def system_of(context: Scope) -> str:
        with story_scope.scoped(context), mock.patch.object(ai_client, "_reply", return_value=reply) as replied:
            _generate("問い", _Answer, system="生成ごとの指示", style_scope=scope)
        args = replied.call_args.args[1]
        return args[args.index("--system-prompt") + 1]

    # 入口が文脈に立てた作品の指示を、全体の行と範囲の行のあいだに足す
    in_context = system_of(Scope(story_id=world.story_id))
    assert in_context.index(everywhere) < in_context.index(in_story) < in_context.index(own)
    assert in_story not in system_of(Scope())
