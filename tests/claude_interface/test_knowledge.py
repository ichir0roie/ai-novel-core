import json

from pydantic import BaseModel
from sqlalchemy import select

from data_access_logic.episode.apply_outcomes import ApplyOutcomes
from data_access_logic.episode.outcomes import CharacterOutcome
from data_access_logic.idea.commit_idea import CommitIdea
from data_access_logic.idea.form import IdeaCreateForm
from data_access_logic.idea.record import IdeaHistoryRow
from data_access_logic.knowers import KnowerRow
from data_access_logic.knowledge import steps as knowledge_steps
from data_access_logic.knowledge.models import CastMember, KnowableRow, KnowledgeTargets, Learned, LearnedDraft, Residence
from data_access_logic.knowledge.resolve_knowledge import ResolveKnowledge
from data_access_logic.location.form import LocationUpdateForm
from data_access_logic.location.record import LocationHistoryRow
from data_access_logic.location.update_location import UpdateLocation
from data_access_logic.step import output_adapter
from db.schema import Episode, IdeaHistory, LocationHistory, Plot, StyleScope, get_env_session
from db.stamp import Stamp


class _FakeAI:
    """(人物の名前, 行の名前) ごとに、知った時刻を決め打ちで挙げる(空ならいまの時刻)。"""

    def __init__(self, learned: dict[tuple[str, str], str | None]):
        self.learned = learned
        self.prompts: list[dict] = []

    def generate[Output: BaseModel](self, prompt: str, output: type[Output], system: str | None = None,
                                    style_scope: StyleScope | None = None, **_) -> Output | None:
        assert style_scope == StyleScope.KNOWLEDGE
        request = json.loads(prompt.rsplit("\n", 1)[0])
        self.prompts.append(request)
        learned = [Learned(character=member["番号"], row=row["番号"], learned_at=self.learned[(member["名前"], row["名前"])])
                   for member in request["人物"] for row in request["行"]
                   if (member["名前"], row["名前"]) in self.learned]
        return output.model_validate(LearnedDraft(learned=learned).model_dump())


def _row_names(fake: _FakeAI) -> list[str]:
    return [row["名前"] for request in fake.prompts for row in request["行"]]


def test_resolve_knowledge(shown, world):
    taro, hanako = world.character_ids
    # 前に回したテストの行が残るので、名前を回ごとに変える
    lamp_name = f"テスト灯具{world.episode_id}号"
    idea = shown(CommitIdea(IdeaCreateForm(name=lamp_name, kind="道具", text="作り方は伏せられている", histories=[
        IdeaHistoryRow(start="1150/01/01", name=lamp_name, knowers=[KnowerRow(knower_id=hanako, start="1180/01/01")]),
        IdeaHistoryRow(location_id=world.neighbor_id, start="1150/01/01", name="テスト村の灯具")])))
    shown(UpdateLocation(LocationUpdateForm(id=world.location_id, histories=[
        LocationHistoryRow(start=1190, description="テスト都に市が立つ"),
        # 話の時刻より後の来歴は挙げない
        LocationHistoryRow(start=1250, description="テスト都の先のこと")])))
    with get_env_session() as s:
        plot = s.get_one(Episode, world.episode_id).plot
        assert plot is not None
        plot.text = f"{lamp_name}を市で売る"
        s.commit()
    fake = _FakeAI({("テスト太郎", lamp_name): "1100/01/01", ("テスト太郎", "テスト都"): None,
                    # もう知っている人物を挙げても足さない
                    ("テスト花子", lamp_name): "1190/01/01"})

    result = shown(ResolveKnowledge(episode_id=world.episode_id, ai=fake))

    # 話一つに AI は一回
    [request] = fake.prompts
    assert [member["名前"] for member in request["人物"]] == ["テスト太郎", "テスト花子"]
    lamp_row = next(row for row in request["行"] if row["名前"] == lamp_name)
    assert lamp_row["もう知っている人物"] == ["テスト花子"]
    assert result["added"] == 2
    rows = {row["name"]: row["id"] for row in idea["histories"]}
    with get_env_session() as s:
        lamp = s.get_one(IdeaHistory, rows[lamp_name])
        # 行の始まりより前に知ったとは言えないので、行の始まりにそろえる
        assert {knower.knower_id: knower.start for knower in lamp.knowers} == {
            hanako: Stamp.parse("1180/01/01"), taro: Stamp.parse("1150/01/01")}
        # プロットに名前の出ないアイデアは挙げない
        assert s.get_one(IdeaHistory, rows["テスト村の灯具"]).knowers == []
        places = {row.description: row for row in s.scalars(
            select(LocationHistory).where(LocationHistory.location_id == world.location_id)).all()}
        # 知った時刻が空なら話の終わりの時刻。挙げなかった花子は足さない
        assert {knower.knower_id: knower.start for knower in places["テスト都に市が立つ"].knowers} == {
            taro: Stamp.parse("1200/04/01 18:00:00")}
        assert places["テスト都の先のこと"].knowers == []

    # みなが知った行は、次からは出さない。知らなかった花子の行は残る(知らないことは書いていない)
    again = _FakeAI({})
    shown(ResolveKnowledge(episode_id=world.episode_id, ai=again))
    assert lamp_name not in _row_names(again)
    assert "テスト都" in _row_names(again)


def test_resolve_knowledge_of_a_plot(shown, world):
    taro, _ = world.character_ids
    name = f"テスト合言葉{world.episode_id}号"
    idea = shown(CommitIdea(IdeaCreateForm(name=name, kind="言葉", text="本質", histories=[
        IdeaHistoryRow(start="1150/01/01", name=name)])))
    with get_env_session() as s:
        plot_id = s.get_one(Episode, world.episode_id).plot_id
    with get_env_session() as s:
        plot = s.get_one(Plot, plot_id)
        plot.text = f"太郎が{name}を教わる"
        s.commit()
    fake = _FakeAI({("テスト太郎", name): None})

    result = shown(ResolveKnowledge(plot_id=plot_id, ai=fake))

    assert result["added"] == 1
    with get_env_session() as s:
        [knower] = s.get_one(IdeaHistory, idea["histories"][0]["id"]).knowers
        assert knower.knower_id == taro


def test_apply_outcomes_adds_learned_ideas(shown, world):
    taro, _ = world.character_ids
    name = f"テスト呼び名{world.episode_id}号"
    idea = shown(CommitIdea(IdeaCreateForm(name=f"テスト本質{world.episode_id}号", kind="道具", text="本質", histories=[
        IdeaHistoryRow(start="1150/01/01", name=name)])))

    result = shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[
        CharacterOutcome(character_id=taro, learned=[name, name, "どこにも無い呼び名"])]))

    assert result["learned"] == [f"テスト太郎: {name}"]
    assert any("どこにも無い呼び名" in line for line in result["skipped"])
    with get_env_session() as s:
        [knower] = s.get_one(IdeaHistory, idea["histories"][0]["id"]).knowers
        # 話の時刻の直後から知る
        assert (knower.knower_id, knower.start) == (taro, Stamp.parse("1200/04/01 12:00:01"))


def test_knowledge_targets_round_trip_through_api():
    # web のセッションは段の出力を JSON で受け取り、出力の型に読み直す。プロンプトの形(日本語の見出し)で運ぶと読めない
    targets = KnowledgeTargets(
        time=Stamp.parse("1200/01/01"), place="テスト都", happened="市が立つ",
        cast=[CastMember(character_id=1, name="テスト太郎", age=20, text="商人",
                         residences=[Residence(place="テスト都", start=Stamp.parse("1180/01/01"))])],
        rows=[KnowableRow(table="idea_history", id=2, name="テスト灯具", essence_name="灯具", essence="伏せた作り方",
                          detail="明るい", knower_ids=[1])])
    adapter = output_adapter(knowledge_steps.knowledge_targets)

    assert adapter.validate_python(adapter.dump_python(targets, mode="json")) == targets
