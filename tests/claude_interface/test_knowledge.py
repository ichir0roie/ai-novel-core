import json

from pydantic import BaseModel
from sqlalchemy import select

from data_access_logic.idea.commit_idea import CommitIdea
from data_access_logic.idea.form import IdeaCreateForm
from data_access_logic.idea.record import IdeaHistoryRow
from data_access_logic.knowers import KnowerRow
from data_access_logic.knowledge.models import Decision, KnowledgeDraft
from data_access_logic.knowledge.resolve_knowledge import ResolveKnowledge
from data_access_logic.location.form import LocationUpdateForm
from data_access_logic.location.record import LocationHistoryRow
from data_access_logic.location.update_location import UpdateLocation
from db.schema import Episode, IdeaHistory, LocationHistory, StyleScope, get_env_session
from db.stamp import Stamp


class _FakeAI:
    """行の名前ごとに、知った時刻を決め打ちで答える(名前の無い行は知らないと答える)。"""

    def __init__(self, learned: dict[str, str]):
        self.learned = learned
        self.prompts: list[dict] = []

    def generate[Output: BaseModel](self, prompt: str, output: type[Output], system: str | None = None,
                                    style_scope: StyleScope | None = None, **_) -> Output | None:
        assert style_scope == StyleScope.KNOWLEDGE
        request = json.loads(prompt.rsplit("\n", 1)[0])
        self.prompts.append(request)
        decisions = [Decision(number=row["番号"], known=row["名前"] in self.learned, learned_at=self.learned.get(row["名前"]))
                     for row in request["行"]]
        return output.model_validate(KnowledgeDraft(decisions=decisions).model_dump())


def _rows_for(fake: _FakeAI, character_name: str) -> list[str]:
    return [row["名前"] for request in fake.prompts if request["人物"]["名前"] == character_name for row in request["行"]]


def test_resolve_knowledge(shown, world):
    taro, hanako = world.character_ids
    # 前に回したテストの行が残るので、名前を回ごとに変える
    lamp_name = f"テスト灯具{world.episode_id}号"
    idea = shown(CommitIdea(IdeaCreateForm(name=lamp_name, kind="道具", text="作り方は伏せられている", histories=[
        IdeaHistoryRow(start="1150/01/01", name=lamp_name, knowers=[KnowerRow(knower_id=hanako, start="1180/01/01")]),
        IdeaHistoryRow(location_id=world.neighbor_id, start="1150/01/01", name="テスト村の灯具")])))
    shown(UpdateLocation(LocationUpdateForm(id=world.location_id, histories=[
        LocationHistoryRow(start=1190, description="テスト都に市が立つ"),
        # 話の時刻より後の来歴は決めない
        LocationHistoryRow(start=1250, description="テスト都の先のこと")])))
    with get_env_session() as s:
        plot = s.get_one(Episode, world.episode_id).plot
        assert plot is not None
        plot.text = f"{lamp_name}を市で売る"
        s.commit()
    fake = _FakeAI({lamp_name: "1100/01/01", "テスト都": "1300/01/01"})

    result = shown(ResolveKnowledge(episode_id=world.episode_id, ai=fake))

    # 花子はアイデアの行をもう知っているので、場所の来歴だけを決める
    assert _rows_for(fake, "テスト太郎").count(lamp_name) == 1
    assert lamp_name not in _rows_for(fake, "テスト花子")
    assert "テスト都" in _rows_for(fake, "テスト花子")
    assert result["added"] >= 3
    rows = {row["name"]: row["id"] for row in idea["histories"]}
    with get_env_session() as s:
        lamp = s.get_one(IdeaHistory, rows[lamp_name])
        # 行の始まりより前に知ったとは言えないので、行の始まりにそろえる
        assert {knower.knower_id: knower.start for knower in lamp.knowers} == {
            hanako: Stamp.parse("1180/01/01"), taro: Stamp.parse("1150/01/01")}
        # プロットに名前の出ないアイデアは決めない
        assert s.get_one(IdeaHistory, rows["テスト村の灯具"]).knowers == []
        places = {row.description: row for row in s.scalars(
            select(LocationHistory).where(LocationHistory.location_id == world.location_id)).all()}
        # 話の時刻より後に知ったとは言えないので、話の時刻にそろえる
        assert {knower.knower_id: knower.start for knower in places["テスト都に市が立つ"].knowers} == {
            taro: Stamp.parse("1200/04/01 12:00:00"), hanako: Stamp.parse("1200/04/01 12:00:00")}
        assert places["テスト都の先のこと"].knowers == []

    # 決めた行は、次からは決めない
    again = _FakeAI({})
    shown(ResolveKnowledge(episode_id=world.episode_id, ai=again))
    assert lamp_name not in _rows_for(again, "テスト太郎")
    assert "テスト都" not in _rows_for(again, "テスト太郎")
