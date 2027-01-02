"""claude が CLI から `show()` で呼ぶ、話(`data_access_logic/episode/`)の入口。"""
import pytest
from sqlalchemy import select

from data_access_logic.episode.apply_outcomes import ApplyOutcomes
from data_access_logic.episode.commit_episode import CommitEpisode
from data_access_logic.character.parameters import parameters_at
from data_access_logic.plot.commit_plot import CommitPlot
from data_access_logic.plot.form import PlotForm
from data_access_logic.episode.delete_episode import DeleteEpisode
from data_access_logic.episode.read_episode_text_diffs import ReadEpisodeTextDiffs
from data_access_logic.episode.read_episode_text_history import ReadEpisodeTextHistory
from data_access_logic.episode.form import EpisodeCommitForm, EpisodeReviseForm
from data_access_logic.episode.outcomes import (
    CharacterOutcome, MetCharacter, RelationTie, StaleLine, WornItem, outcome_time,
)
from data_access_logic.episode.clear_outcomes import ClearOutcomes
from data_access_logic.episode.read_outcomes import ReadOutcomes
from data_access_logic.episode.read_episodes import ReadEpisodes
from data_access_logic.episode.revise_episode import ReviseEpisode
from data_access_logic.episode.summarize_episodes import SummarizeEpisodes
from data_access_logic.episode.update_episode_summary import UpdateEpisodeSummary
from data_access_logic.social_group.commit_social_group_member import CommitSocialGroupMember
from data_access_logic.social_group.form import SocialGroupMemberCreateForm
from data_access_logic.social_group.record import SocialGroupMemberTermRow
from db.schema import (
    Character, CharacterHistory, CharacterLocation, CharacterParameter, CharacterRelation, CharacterRelationHistory, CharacterSkill,
    CharacterSkillHistory, Episode, EpisodeTextHistory, Idea, IdeaHistoryKnower, SocialGroup, get_env_session,
)
from db.stamp import Stamp
from tool.test.episodes import episode_with_plot


def test_commit_episode(shown, world, mock_ai):
    memo = "夜に港で取引がまとまる"
    plot = shown(CommitPlot(PlotForm(
        story_id=world.story_id, name="テスト第二話", text=memo, start="1200/04/01 15:00:00", end="1200/04/01 20:00:00",
        location_id=world.location_id, character_ids=world.character_ids)))
    result = shown(CommitEpisode(EpisodeCommitForm(
        plot_id=plot["id"], main_text="夜になった。\n取引がまとまった。")))

    assert result["story_id"] == world.story_id
    assert (result["title"], result["plot_text"]) == ("テスト第二話", memo)
    assert "取引がまとまった。" in result["main_text"]
    assert result["letters"] == len(result["main_text"])
    assert (result["start"], result["end"]) == ("1200/04/01 15:00:00", "1200/04/01 20:00:00")
    assert result["location_id"] == world.location_id
    assert result["character_ids"] == world.character_ids
    # 確定のあとに AI を回さない(世界への反映は `ApplyOutcomes`)
    assert not mock_ai.calls


def test_read_episodes(shown, world):
    result = shown(ReadEpisodes(story_id=world.story_id, count=5, before="1200/12/31", text=True))

    assert [episode["id"] for episode in result] == [world.episode_id]
    assert result[0]["main_text"] == "市で二人が出会った。"


def test_apply_outcomes_without_ai(shown, world, mock_ai):
    taro, hanako = world.character_ids
    # 差分は話の終わりに入る
    time = "1200/04/01 18:00:00"
    with get_env_session() as s:
        coat = CharacterSkill(character_id=hanako, name="灰色の外套", kind="装い", text="灰色の外套",
                              histories=[CharacterSkillHistory(start="1199/01/01", description="灰色の外套を羽織っている")])
        s.add(coat)
        s.commit()
        coat_id = coat.id
        hanako_histories = s.query(CharacterHistory).filter_by(character_id=hanako).count()

    result = shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[
        CharacterOutcome(character_id=taro, histories=["花子が借金を隠していると知った"],
                         # 太郎から花子へはすでに「幼なじみ」があるので足さない
                         met=[MetCharacter(character_id=hanako, relation="重ねた関係", history="市で会った")],
                         # すでにある関係(幼なじみ)の来歴に足す。同じ相手の二行目は足さない
                         ties=[RelationTie(character_id=hanako, history="また寝坊をからかわれ、言い返さずに流した"),
                               RelationTie(character_id=hanako, history="二行目")],
                         worn=[WornItem(name="短剣", description="市で短剣を買って腰に差した")], moved_to="テスト村"),
        CharacterOutcome(character_id=hanako,
                         met=[MetCharacter(character_id=taro, relation="市で出会った人", history="市で名乗り合った")],
                         # 登場人物でない相手には足さない
                         ties=[RelationTie(character_id=0, history="話に出ない人への行")],
                         removed=["灰色の外套", "持っていない物"]),
        CharacterOutcome(character_id=0, histories=["話に出ない人の行"]),
    ]))

    assert not mock_ai.calls
    assert result["histories"] == 1
    assert result["relations"] == ["テスト花子→テスト太郎: 市で出会った人"]
    assert result["ties"] == ["テスト太郎→テスト花子: また寝坊をからかわれ、言い返さずに流した"]
    assert result["worn"] == ["テスト太郎: 短剣"]
    assert result["removed"] == ["テスト花子: 灰色の外套"]
    assert result["moves"] == ["テスト太郎 → テスト村"]
    assert len(result["skipped"]) == 4
    with get_env_session() as s:
        # 知ったことは知った本人だけが知る行にし、秘密を持つ人物(花子)の行には触れない
        learned = s.scalars(select(CharacterHistory).where(
            CharacterHistory.character_id == taro, CharacterHistory.description == "花子が借金を隠していると知った")).one()
        assert str(learned.start) == time
        assert [knower.knower_id for knower in learned.knowers] == [taro]
        assert s.query(CharacterHistory).filter_by(character_id=hanako).count() == hanako_histories
        assert [str(history.end) for history in s.get_one(CharacterSkill, coat_id).histories] == [time]
        dagger = s.scalars(select(CharacterSkill).where(CharacterSkill.character_id == taro,
                                                        CharacterSkill.name == "短剣")).one()
        assert dagger.kind == "装い" and [str(history.start) for history in dagger.histories] == [time]
        assert s.scalars(select(CharacterLocation.location_id).where(
            CharacterLocation.character_id == taro, CharacterLocation.start == time)).all() == [world.neighbor_id]
        assert s.query(CharacterRelation).filter_by(character_1_id=taro, character_2_id=hanako).count() == 1
        tied = s.scalars(select(CharacterRelationHistory).join(CharacterRelation).where(
            CharacterRelation.character_1_id == taro, CharacterRelation.character_2_id == hanako,
            CharacterRelationHistory.start == time)).all()
        assert [row.description for row in tied] == ["また寝坊をからかわれ、言い返さずに流した"]


def test_apply_outcomes_replaces_the_look_of_a_worn_item(shown, world, mock_ai):
    taro, _ = world.character_ids
    time = "1200/04/01 18:00:00"
    with get_env_session() as s:
        coat = CharacterSkill(character_id=taro, name="灰色の外套", kind="装い", text="灰色の外套",
                              histories=[CharacterSkillHistory(start="1199/01/01", description="灰色の外套を羽織っている")])
        s.add(coat)
        s.commit()
        coat_id = coat.id

    def wear(description: str) -> list[str]:
        return shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[CharacterOutcome(
            character_id=taro, worn=[WornItem(name="灰色の外套", description=description)])]))["worn"]

    # 同じ姿なら足さない
    assert wear("灰色の外套を羽織っている") == []
    assert wear("灰色の外套の袖が破れている") == ["テスト太郎: 灰色の外套"]

    with get_env_session() as s:
        looks = [(row.description, str(row.start), row.end and str(row.end)) for row in s.get_one(CharacterSkill, coat_id).histories]
    # 前の姿は話の時刻で終える。終えないと、着ている姿が二つ並んで人物役に渡る
    assert sorted(looks) == sorted([("灰色の外套を羽織っている", "1199/01/01 00:00:00", time), ("灰色の外套の袖が破れている", time, None)])


def test_apply_outcomes_corrects_lines_the_episode_made_false(shown, world, mock_ai):
    taro, hanako = world.character_ids
    time = "1200/04/01 18:00:00"
    with get_env_session() as s:
        relation = s.scalars(select(CharacterRelation).where(
            CharacterRelation.character_1_id == taro, CharacterRelation.character_2_id == hanako)).one()
        owed = CharacterRelationHistory(character_relation_id=relation.id, start="1199/02/01",
                                        description="花子に銀貨を借りたまま、まだ返していない")
        partly = CharacterHistory(character_id=taro, start="1199/01/01", kind="持ち物",
                                  description="港で買った杖をついて歩いている。折れた足はまだ治らない")
        wholly = CharacterHistory(character_id=taro, start="1199/03/01", description="妹がどこにいるのか、まだ分からない")
        s.add_all([owed, partly, wholly])
        s.commit()
        owed_id, partly_id, wholly_id = owed.id, partly.id, wholly.id

    result = shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[CharacterOutcome(character_id=taro, stale=[
        # 人物役は、いつからかと種別の付いた形で行を読み、その頭を写して指す
        StaleLine(line="1年前から、持ち物: 港で買った杖をついて歩いている。", rest="港で買った杖"),
        StaleLine(line="妹がどこにいるのか、まだ分からない", rest=""),
        # 関係の来歴の行には終わりが無いので、知らせるだけ
        StaleLine(line="花子に銀貨を借りたまま、まだ返していない", rest=""),
        StaleLine(line="どの行にも無い文を指している", rest="")])]))

    assert len(result["corrected"]) == 2 and len(result["skipped"]) == 2
    assert str(owed_id) in result["skipped"][0]
    with get_env_session() as s:
        assert (s.get_one(CharacterHistory, partly_id).description, s.get_one(CharacterHistory, partly_id).end) == ("港で買った杖", None)
        # 前の話を演じ直す人物役には要るので、消さずに終える
        assert str(s.get_one(CharacterHistory, wholly_id).end) == time
        assert s.get_one(CharacterRelationHistory, owed_id).description == "花子に銀貨を借りたまま、まだ返していない"


def test_apply_outcomes_changes_the_looks_from_the_episode(shown, world, mock_ai):
    taro, _ = world.character_ids
    time = "1200/04/01 18:00:00"
    outcomes = [CharacterOutcome(character_id=taro, appearance="髪が胸まで伸び、ひもで一つに結んでいる。")]

    assert shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=outcomes))["looks"] == [
        "テスト太郎: 髪が胸まで伸び、ひもで一つに結んでいる。"]
    # 同じ外見なら行を足さない
    assert shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=outcomes))["looks"] == []

    with get_env_session() as s:
        character = s.get_one(Character, taro)
        # 話の前の時刻では、前の外見のまま。ほかの値は変わらない
        before, after = (parameters_at(character, Stamp.parse(at)) for at in ("1200/04/01 12:00:00", time))
        assert before.appearance != after.appearance == "髪が胸まで伸び、ひもで一つに結んでいる。"
        assert before.model_copy(update={"appearance": None}) == after.model_copy(update={"appearance": None})


def test_read_outcomes_gives_the_rows_and_the_summary(shown, world, mock_ai):
    taro, hanako = world.character_ids
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[
        CharacterOutcome(character_id=taro, histories=["市で花子と再会した"],
                         ties=[RelationTie(character_id=hanako, history="寝坊をからかわれた")],
                         worn=[WornItem(name="短剣", description="短剣を腰に差している")])]))
    shown(SummarizeEpisodes(episode_id=world.episode_id))
    text = "市・テスト太郎、テスト花子: 二人が出会った。"
    shown(UpdateEpisodeSummary(world.episode_id, text))

    result = shown(ReadOutcomes(world.episode_id))

    assert result["reflected"] and result["summary"] == text
    rows = {row["kind"]: row for row in result["rows"]}
    assert {kind: row["character"] for kind, row in rows.items()} == dict.fromkeys(("来歴", "関係の来歴", "装い"), "テスト太郎")
    # 話より前からの行は入らない。返った id で、直す・消す入口に渡せる
    with get_env_session() as s:
        assert s.get_one(CharacterHistory, rows["来歴"]["id"]).description == "市で花子と再会した"
        assert s.get_one(CharacterRelationHistory, rows["関係の来歴"]["id"]).description == "寝坊をからかわれた"
        assert s.get_one(CharacterSkillHistory, rows["装い"]["id"]).description == "短剣を腰に差している"
    # 本文を変えていなければ、直した要約は作り直されない
    calls = len(mock_ai.calls)
    shown(SummarizeEpisodes(episode_id=world.episode_id))
    assert len(mock_ai.calls) == calls and shown(ReadOutcomes(world.episode_id))["summary"] == text


def test_outcome_time_without_an_end_comes_right_after_the_start():
    start = Stamp.parse("1200/04/01 12:00:00")

    assert str(outcome_time(start, None)) == str(outcome_time(start, start)) == "1200/04/01 12:00:01"


def test_read_outcomes_also_gives_rows_written_at_the_older_times(shown, world):
    taro, _ = world.character_ids
    # 差分の時刻が、話の時刻ちょうど・その直後だったころに入れた行
    with get_env_session() as s:
        s.add_all([CharacterHistory(character_id=taro, start=start, description=text) for start, text in (
            ("1200/04/01 12:00:00", "ちょうどの行"), ("1200/04/01 12:00:01", "直後の行"))])
        s.commit()
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[CharacterOutcome(character_id=taro, histories=["今の行"])],
                        allow_existing=True))

    result = shown(ReadOutcomes(world.episode_id))

    assert result["time"] == "1200/04/01 18:00:00"
    assert [row["text"] for row in result["rows"]] == ["ちょうどの行", "直後の行", "今の行"]


def test_read_outcomes_gives_what_a_relation_says(shown, world):
    taro, hanako = world.character_ids
    with get_env_session() as s:
        s.get_one(CharacterRelation, world.relation_id).start = Stamp.parse("1200/04/01 12:00:01")
        s.commit()
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[CharacterOutcome(
        character_id=hanako, met=[MetCharacter(character_id=taro, relation="市の店の人", history="市で名乗り合った")])]))

    rows = shown(ReadOutcomes(world.episode_id))["rows"]

    # 説明も次の話の人物役に渡る。差分から足した関係の説明は、関係の名前と同じなので重ねない
    assert [row["text"] for row in rows if row["kind"] == "関係"] == [
        "テスト花子: 幼なじみ / 説明: 同じ通りで育った", "テスト太郎: 市の店の人"]


def test_read_outcomes_leaves_out_what_the_previous_episode_left(shown, world):
    taro, _ = world.character_ids
    # この話の時刻ちょうどに終わる前の話
    with get_env_session() as s, s.begin():
        before = episode_with_plot(s, world.story_id, "テスト前の話", location_id=world.location_id, character_ids=[taro],
                                   main_text="朝、太郎が市へ来た。", start="1200/04/01 06:00:00", end="1200/04/01 12:00:00").id
    shown(ApplyOutcomes(episode_id=before, outcomes=[CharacterOutcome(character_id=taro, histories=["朝、市へ来た"])]))

    assert [row["text"] for row in shown(ReadOutcomes(before))["rows"]] == ["朝、市へ来た"]
    result = shown(ReadOutcomes(world.episode_id))
    assert result["rows"] == [] and not result["reflected"]


def test_read_outcomes_takes_a_summarized_episode_as_reflected(shown, world, mock_ai):
    taro, _ = world.character_ids
    # 話の時刻ちょうどの行は、話の前から決まっていたこととしても足されるので、それだけでは反映したと言えない
    with get_env_session() as s:
        s.add(CharacterHistory(character_id=taro, start="1200/04/01 12:00:00", description="市に店を出している"))
        s.commit()
    assert not shown(ReadOutcomes(world.episode_id))["reflected"]

    shown(SummarizeEpisodes(episode_id=world.episode_id))

    assert shown(ReadOutcomes(world.episode_id))["reflected"]


def test_read_outcomes_does_not_count_what_the_plot_taught_as_reflected(shown, world):
    taro, _ = world.character_ids
    # 本文を書く前に、プロットから足された知る相手
    with get_env_session() as s:
        [history] = s.get_one(Idea, world.idea_id).histories
        s.add(IdeaHistoryKnower(idea_history_id=history.id, knower_id=taro, start="1200/04/01 13:00:00"))
        s.commit()

    result = shown(ReadOutcomes(world.episode_id))

    assert [row["text"] for row in result["rows"]] == ["テスト術"] and not result["reflected"]


def test_read_outcomes_gives_ended_rows_and_what_they_joined_and_learned(shown, world, mock_ai):
    taro, _ = world.character_ids
    time = "1200/04/01 18:00:00"
    with get_env_session() as s:
        joined, heard = (SocialGroup(name=name, kind="隊", story_id=world.story_id) for name in ("テスト反映隊", "テスト反映組"))
        s.add_all([joined, heard, CharacterHistory(character_id=taro, start="1199/01/01",
                                                   description="妹がどこにいるのか、まだ分からない")])
        s.commit()
        joined_id = joined.id
    shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=joined_id, character_id=taro, start=time, text="隊長に拾われた新入り",
        terms=[SocialGroupMemberTermRow(role="隊員", start=time)])))
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[CharacterOutcome(
        character_id=taro, moved_to="テスト村", learned=["テスト術", "テスト反映組"],
        stale=[StaleLine(line="妹がどこにいるのか、まだ分からない", rest="")])]))

    rows = shown(ReadOutcomes(world.episode_id))["rows"]

    # どれも次の話の人物役に渡るので、本文と突き合わせる
    assert [(row["kind"], row["text"], row["ended"]) for row in rows] == [
        ("来歴", "妹がどこにいるのか、まだ分からない", True), ("居場所", "テスト村", False),
        ("所属", "テスト反映隊: 隊員 / 説明: 隊長に拾われた新入り", False), ("知った呼び名", "テスト術", False), ("知った群れ", "テスト反映組", False)]


def test_revise_episode(shown, world, mock_ai):
    result = shown(ReviseEpisode(EpisodeReviseForm(id=world.episode_id, main_text="市で二人が出会い、名乗り合った。")))

    assert "名乗り合った。" in result["main_text"]
    # プロット・題には触らない
    assert result["plot_text"] and result["title"]


def _text_history(episode_id: int) -> list[str]:
    with get_env_session() as s:
        return list(s.scalars(select(EpisodeTextHistory.main_text)
                              .where(EpisodeTextHistory.episode_id == episode_id).order_by(EpisodeTextHistory.id)))


def test_text_history_keeps_replaced_text(world, mock_ai):
    original = "市で二人が出会った。"
    # 推敲・確定(GUI の保存もこの入口)・ORM の直接の書き換えのどれでも、直す前の本文が残る
    ReviseEpisode(EpisodeReviseForm(id=world.episode_id, main_text="一回目")).run()
    CommitEpisode(EpisodeCommitForm(id=world.episode_id, main_text="二回目")).run()
    with get_env_session() as s:
        s.get_one(Episode, world.episode_id).main_text = "三回目"
        s.commit()

    assert _text_history(world.episode_id) == [original, "一回目", "二回目"]


def test_text_history_skips_unchanged_and_empty_text(shown, world, mock_ai):
    # 本文を変えない保存と、同じ本文の入れ直しは残さない
    CommitEpisode(EpisodeCommitForm(id=world.episode_id, instruction="指示だけ直す")).run()
    CommitEpisode(EpisodeCommitForm(id=world.episode_id, main_text="市で二人が出会った。")).run()
    assert _text_history(world.episode_id) == []

    # 枠だけの話(空の本文)に初めて書いたときは、残す本文が無い
    plot = shown(CommitPlot(PlotForm(story_id=world.story_id, name="枠")))
    frame = shown(CommitEpisode(EpisodeCommitForm(plot_id=plot["id"])))
    CommitEpisode(EpisodeCommitForm(id=frame["id"], main_text="初めて書いた")).run()
    assert _text_history(frame["id"]) == []


def test_read_text_history_and_diffs(shown, world, mock_ai):
    for text in ["一行目\n二行目", "一行目\n二行目を直した", "一行目\n二行目を直した\n三行目", "零行目\n一行目\n二行目を直した\n三行目"]:
        ReviseEpisode(EpisodeReviseForm(id=world.episode_id, main_text=text)).run()

    # 既定は直近 3 件。新しい順に、直す前の本文
    history = shown(ReadEpisodeTextHistory(world.episode_id))
    assert [version["main_text"] for version in history] == [
        "一行目\n二行目を直した\n三行目", "一行目\n二行目を直した", "一行目\n二行目"]
    assert len(shown(ReadEpisodeTextHistory(world.episode_id, version_count=10))) == 4

    # 差分だけ。一番新しい直しは今の本文と、その前は一つ新しい履歴と比べる
    diffs = shown(ReadEpisodeTextDiffs(world.episode_id, change_count=2))
    assert [diff["history_id"] for diff in diffs] == [version["id"] for version in history[:2]]
    assert diffs[0]["diff"].splitlines()[2:] == ["@@ -0,0 +1 @@", "+零行目"]
    assert diffs[1]["diff"].splitlines()[3:] == ["+三行目"]
    assert "一行目" not in diffs[1]["diff"]


def test_delete_episode_removes_text_history(world, mock_ai):
    ReviseEpisode(EpisodeReviseForm(id=world.episode_id, main_text="直した")).run()
    DeleteEpisode(world.episode_id).run()

    assert _text_history(world.episode_id) == []


def test_revise_episode_runs_no_ai(world, mock_ai):
    with get_env_session() as s:
        before = s.query(CharacterRelation).count()

    ReviseEpisode(EpisodeReviseForm(id=world.episode_id, main_text="市で花子が太郎に名乗った。")).run()

    # 本文から関係・居場所を動かさず、ミーム・種も抜き出さない
    assert not mock_ai.calls
    with get_env_session() as s:
        assert s.query(CharacterRelation).count() == before


def test_clear_outcomes_takes_back_what_the_episode_left(shown, world):
    taro, hanako = world.character_ids
    with get_env_session() as s:
        s.add_all([
            CharacterHistory(character_id=taro, start="1199/01/01", description="妹がどこにいるのか、まだ分からない"),
            CharacterSkill(character_id=taro, name="灰色の外套", kind="装い", text="灰色の外套",
                           histories=[CharacterSkillHistory(start="1199/01/01", description="灰色の外套を羽織っている")])])
        s.commit()
    before = _state(taro, hanako)
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[
        CharacterOutcome(character_id=taro, histories=["市で花子と再会した"], moved_to="テスト村", learned=["テスト術"],
                         ties=[RelationTie(character_id=hanako, history="寝坊をからかわれた")], appearance="髪を短く切った",
                         worn=[WornItem(name="短剣", description="短剣を腰に差している")], removed=["灰色の外套"],
                         stale=[StaleLine(line="妹がどこにいるのか、まだ分からない", rest="")]),
        CharacterOutcome(character_id=hanako, met=[MetCharacter(character_id=taro, relation="市の人", history="名乗り合った")])]))
    after = _state(taro, hanako)
    assert after != before

    tried = shown(ClearOutcomes(world.episode_id))
    # 付けなければ、何が変わるかを返すだけ
    assert not tried["applied"] and _state(taro, hanako) == after
    cleared = shown(ClearOutcomes(world.episode_id, apply=True))

    assert _state(taro, hanako) == before
    assert (cleared["deleted"], cleared["reopened"]) == (tried["deleted"], tried["reopened"])
    assert len(cleared["reopened"]) == 3 and cleared["kept"] == []
    assert shown(ReadOutcomes(world.episode_id))["rows"] == []


def _state(*character_ids: int) -> list[tuple]:
    """差分が触る行の、時刻と中身。"""
    with get_env_session() as s:
        relation_ids = s.scalars(select(CharacterRelation.id).where(CharacterRelation.character_1_id.in_(character_ids))).all()
        skill_ids = s.scalars(select(CharacterSkill.id).where(CharacterSkill.character_id.in_(character_ids))).all()
        found = [
            *s.execute(select(CharacterHistory.description, CharacterHistory.end).where(CharacterHistory.character_id.in_(character_ids))),
            *s.execute(select(CharacterRelation.relation, CharacterRelation.end).where(CharacterRelation.id.in_(relation_ids))),
            *s.execute(select(CharacterRelationHistory.description, CharacterRelationHistory.start).where(
                CharacterRelationHistory.character_relation_id.in_(relation_ids))),
            *s.execute(select(CharacterSkill.name, CharacterSkill.kind).where(CharacterSkill.id.in_(skill_ids))),
            *s.execute(select(CharacterSkillHistory.description, CharacterSkillHistory.end).where(
                CharacterSkillHistory.character_skill_id.in_(skill_ids))),
            *s.execute(select(CharacterParameter.appearance, CharacterParameter.start).where(
                CharacterParameter.character_id.in_(character_ids))),
            *s.execute(select(CharacterLocation.location_id, CharacterLocation.end).where(
                CharacterLocation.character_id.in_(character_ids))),
            *s.execute(select(IdeaHistoryKnower.idea_history_id, IdeaHistoryKnower.start).where(
                IdeaHistoryKnower.knower_id.in_(character_ids)))]
        return sorted((str(first), str(second)) for first, second in found)


def test_clear_outcomes_keeps_a_relation_a_later_episode_built_on(shown, world):
    taro, hanako = world.character_ids
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[CharacterOutcome(
        character_id=hanako, met=[MetCharacter(character_id=taro, relation="市の人", history="名乗り合った")])]))
    with get_env_session() as s:
        relation = s.scalars(select(CharacterRelation).where(CharacterRelation.character_1_id == hanako)).one()
        s.add(CharacterRelationHistory(character_relation_id=relation.id, start="1201/01/01", description="金を借りた"))
        s.commit()
        relation_id = relation.id

    cleared = shown(ClearOutcomes(world.episode_id, apply=True))

    assert len(cleared["kept"]) == 1 and "市の人" in cleared["kept"][0]
    with get_env_session() as s:
        assert [row.description for row in s.get_one(CharacterRelation, relation_id).histories] == ["金を借りた"]


def test_clear_outcomes_refuses_when_another_episode_ends_at_the_same_time(shown, world):
    taro, _ = world.character_ids
    with get_env_session() as s, s.begin():
        episode_with_plot(s, world.story_id, "テスト裏の話", location_id=world.location_id, character_ids=[taro],
                          main_text="同じころ、太郎は。", start="1200/04/01 15:00:00", end="1200/04/01 18:00:00")

    with pytest.raises(ValueError, match="差分の時刻が同じ話"):
        ClearOutcomes(world.episode_id).run()


def test_apply_outcomes_refuses_what_is_already_applied(shown, world):
    taro, hanako = world.character_ids
    outcomes = [CharacterOutcome(character_id=taro, ties=[RelationTie(character_id=hanako, history="寝坊をからかわれた")])]
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=outcomes))

    with pytest.raises(ValueError, match="関係の来歴 id=.*寝坊をからかわれた"):
        ApplyOutcomes(episode_id=world.episode_id, outcomes=outcomes).run()
    # まだ入れていない人物の差分と、別の行と分かって入れるときは通す
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[CharacterOutcome(character_id=hanako, histories=["太郎をからかった"])]))
    shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=outcomes, allow_existing=True))
    # 外せば、入れ直せる
    shown(ClearOutcomes(world.episode_id, apply=True))
    assert len(shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=outcomes))["ties"]) == 1
