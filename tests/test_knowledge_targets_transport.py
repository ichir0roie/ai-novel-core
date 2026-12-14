from data_access_logic.knowledge import steps
from data_access_logic.knowledge.models import CastMember, KnowableRow, KnowledgeTargets, Residence
from data_access_logic.step import output_adapter
from db.stamp import Stamp, using_calendar


def test_knowledge_targets_survive_the_api():
    """web のセッションは段の出力を JSON で受けて読み直す(`step.run_json` → `web_session/api.call`)。"""
    targets = KnowledgeTargets(
        time=Stamp.parse("1593/03/06 21:00:00"), place="坂の下の空き地", happened="稽古をする",
        cast=[CastMember(character_id=22, name="ラウロ", age=19,
                         residences=[Residence(place="ラウロの家", start=Stamp.parse("1593/01/05 00:00:00"))])],
        rows=[KnowableRow(table="idea_history", id=1, name="アキツの太刀筋", essence_name="アキツの太刀筋",
                          detail="剣の流れ", knower_ids=[22])])
    adapter = output_adapter(steps.knowledge_targets)
    with using_calendar(None):
        returned = adapter.validate_python(adapter.dump_python(targets, mode="json"))
    assert returned == targets
    prompt = returned.for_prompt()
    assert prompt["いま"]["時刻"] == "1593/03/06"
    assert prompt["行"][0]["もう知っている人物"] == ["ラウロ"]
