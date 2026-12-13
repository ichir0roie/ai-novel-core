"""子の行(期間ごとの値・決まった居場所・群れの上下と役と来歴とルールの結び)を一行ずつ足す・直す・消す入口と、
プロット・出来事の結びを一件ずつ結ぶ・外す入口。配列で渡しても、残る行の id が変わらないこと。"""
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from data_access_logic.character.append_parameter import AppendCharacterParameter
from data_access_logic.character.append_routine import AppendCharacterRoutine
from data_access_logic.character.delete_character_location import DeleteCharacterLocation
from data_access_logic.character.delete_parameter import DeleteCharacterParameter
from data_access_logic.character.delete_routine import DeleteCharacterRoutine
from data_access_logic.character.form import CharacterParameterChange, CharacterRoutineChange, CharacterUpdateForm
from data_access_logic.character.read_character import ReadCharacter
from data_access_logic.character.record import CharacterParameterRow, CharacterRoutineRow
from data_access_logic.character.update_character import UpdateCharacter
from data_access_logic.character.update_parameter import UpdateCharacterParameter
from data_access_logic.character.update_routine import UpdateCharacterRoutine
from data_access_logic.event.form import EventUpdateForm
from data_access_logic.event.link_event_characters import LinkEventCharacters
from data_access_logic.event.steps import update_event
from data_access_logic.event.unlink_event_characters import UnlinkEventCharacters
from data_access_logic.knowers import KnowerRow
from data_access_logic.plot.commit_plot import CommitPlot
from data_access_logic.plot.form import PlotForm
from data_access_logic.plot.link_plot import LinkPlot
from data_access_logic.plot.unlink_plot import UnlinkPlot
from data_access_logic.social_group.append_history import AppendSocialGroupHistory
from data_access_logic.social_group.append_member_history import AppendSocialGroupMemberHistory
from data_access_logic.social_group.append_member_term import AppendSocialGroupMemberTerm
from data_access_logic.social_group.append_norm_character import AppendSocialGroupNormCharacter
from data_access_logic.social_group.append_parent import AppendSocialGroupParent
from data_access_logic.social_group.commit_social_group import CommitSocialGroup
from data_access_logic.social_group.commit_social_group_member import CommitSocialGroupMember
from data_access_logic.social_group.commit_social_group_norm import CommitSocialGroupNorm
from data_access_logic.social_group.delete_history import DeleteSocialGroupHistory
from data_access_logic.social_group.delete_member_history import DeleteSocialGroupMemberHistory
from data_access_logic.social_group.delete_member_term import DeleteSocialGroupMemberTerm
from data_access_logic.social_group.delete_norm_character import DeleteSocialGroupNormCharacter
from data_access_logic.social_group.delete_parent import DeleteSocialGroupParent
from data_access_logic.social_group.form import (
    SocialGroupCreateForm, SocialGroupHistoryChange, SocialGroupMemberCreateForm, SocialGroupMemberHistoryChange,
    SocialGroupMemberTermChange, SocialGroupNormCharacterChange, SocialGroupNormCreateForm, SocialGroupParentChange,
    SocialGroupUpdateForm,
)
from data_access_logic.social_group.record import (
    SocialGroupHistoryRow, SocialGroupMemberHistoryRow, SocialGroupMemberTermRow, SocialGroupNormCharacterRow,
    SocialGroupParentRow,
)
from data_access_logic.social_group.update_history import UpdateSocialGroupHistory
from data_access_logic.social_group.update_member_history import UpdateSocialGroupMemberHistory
from data_access_logic.social_group.update_member_term import UpdateSocialGroupMemberTerm
from data_access_logic.social_group.update_norm_character import UpdateSocialGroupNormCharacter
from data_access_logic.social_group.update_parent import UpdateSocialGroupParent
from data_access_logic.social_group.update_social_group import UpdateSocialGroup
from data_access_logic.caller import call
from db.schema import (
    Episode, EventCharacter, PlotCharacter, PlotLink, PlotSocialGroup, SocialGroup, SocialGroupMember, SocialGroupNorm,
    get_env_session,
)
from gui.api import interface


def _character(shown, character_id: int) -> dict:
    return shown(ReadCharacter(character_id=character_id))


def _group(shown, name: str, **fields) -> dict:
    return shown(CommitSocialGroup(SocialGroupCreateForm(name=name, kind="組", **fields)))


def test_update_character_parameter_changes_only_the_given_fields_of_one_row(shown, world):
    taro = world.character_ids[0]
    later = shown(AppendCharacterParameter(character_id=taro, parameter=CharacterParameterRow(
        start="1200/01/01", tone="ぶっきらぼう")))
    born = next(row for row in _character(shown, taro)["parameters"] if row["id"] != later["id"])

    changed = shown(UpdateCharacterParameter(character_parameter_id=born["id"], parameter=CharacterParameterChange(
        tone="丁寧だが早口", dialect=None)))

    assert changed == {**born, "tone": "丁寧だが早口", "dialect": None}
    rows = {row["id"]: row for row in _character(shown, taro)["parameters"]}
    assert rows[born["id"]] == changed
    assert rows[later["id"]]["tone"] == "ぶっきらぼう"

    shown(DeleteCharacterParameter(character_parameter_id=later["id"]))
    assert [row["id"] for row in _character(shown, taro)["parameters"]] == [born["id"]]


def test_passing_rows_with_ids_keeps_them(shown, world):
    taro = world.character_ids[0]
    born = _character(shown, taro)["parameters"][0]

    # 画面は読んだ行を id ごと送り返す。新しい行を先に並べても、今ある行は id で当たる
    updated = shown(UpdateCharacter(CharacterUpdateForm(id=taro, parameters=[
        CharacterParameterRow(start="1200/01/01", tone="ぶっきらぼう"),
        CharacterParameterRow.model_validate({**born, "tone": "丁寧なまま"})])))

    rows = {row["tone"]: row for row in updated["parameters"]}
    assert rows["丁寧なまま"]["id"] == born["id"]
    assert rows["ぶっきらぼう"]["id"] != born["id"]


def test_character_routine_rows(shown, world):
    taro = world.character_ids[0]
    appended = shown(AppendCharacterRoutine(character_id=taro, routine=CharacterRoutineRow(
        location_id=world.location_id, hour_from=9, hour_to=17, text="店を開けている")))

    changed = shown(UpdateCharacterRoutine(character_routine_id=appended["id"], routine=CharacterRoutineChange(hour_to=18)))

    assert (changed["hour_from"], changed["hour_to"], changed["text"]) == (9, 18, "店を開けている")
    assert _character(shown, taro)["routines"] == [changed]
    with pytest.raises(ValidationError):
        CharacterRoutineChange.model_validate({"location_id": None})
    shown(DeleteCharacterRoutine(character_routine_id=appended["id"]))
    assert _character(shown, taro)["routines"] == []


def test_delete_character_location(shown, world):
    taro = world.character_ids[0]
    deleted = shown(DeleteCharacterLocation(character_location_id=world.character_location_id))

    assert deleted["id"] == world.character_location_id
    assert world.character_location_id not in [row["id"] for row in _character(shown, taro)["locations"]]


def test_social_group_parent_rows(shown, world):
    guild = _group(shown, "テストギルド")
    team = _group(shown, "テスト銀の牙")

    appended = shown(AppendSocialGroupParent(social_group_id=team["id"], parent=SocialGroupParentRow(
        parent_social_group_id=guild["id"], member_role="冒険者", start="1180/01/01")))
    changed = shown(UpdateSocialGroupParent(social_group_parent_id=appended["id"], parent=SocialGroupParentChange(
        end="1190/01/01")))

    assert (changed["member_role"], changed["end"]) == ("冒険者", "1190/01/01 00:00:00")
    # 期間の重ならない親の行は、輪にならない
    shown(AppendSocialGroupParent(social_group_id=guild["id"], parent=SocialGroupParentRow(
        parent_social_group_id=team["id"], start="1195/01/01")))
    with pytest.raises(ValueError, match="輪"):
        UpdateSocialGroupParent(social_group_parent_id=appended["id"], parent=SocialGroupParentChange(end=None)).result()
    with pytest.raises(ValueError, match="自分の親"):
        AppendSocialGroupParent(social_group_id=team["id"], parent=SocialGroupParentRow(
            parent_social_group_id=team["id"])).result()

    shown(DeleteSocialGroupParent(social_group_parent_id=appended["id"]))
    with get_env_session() as s:
        assert s.get_one(SocialGroup, team["id"]).parents == []


def test_social_group_history_rows(shown, world):
    taro = world.character_ids[0]
    guild = _group(shown, "テストギルド", histories=[SocialGroupHistoryRow(start="1180/01/01", description="ギルドが開く")])
    first = guild["histories"][0]

    appended = shown(AppendSocialGroupHistory(social_group_id=guild["id"], history=SocialGroupHistoryRow(
        start="1190/01/01", description="港の利権を得る")))
    changed = shown(UpdateSocialGroupHistory(history_id=appended["id"], history=SocialGroupHistoryChange(
        knowers=[KnowerRow(knower_id=taro)])))

    assert changed["description"] == "港の利権を得る"
    assert [knower["knower_id"] for knower in changed["knowers"]] == [taro]
    with pytest.raises(ValidationError):
        SocialGroupHistoryChange.model_validate({"description": None})
    shown(DeleteSocialGroupHistory(history_id=appended["id"]))
    with get_env_session() as s:
        assert [row.id for row in s.get_one(SocialGroup, guild["id"]).histories] == [first["id"]]


def test_social_group_member_rows(shown, world):
    taro = world.character_ids[0]
    guild = _group(shown, "テストギルド")
    member = shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=guild["id"], character_id=taro, start="1185/01/01",
        terms=[SocialGroupMemberTermRow(role="受付", start="1185/01/01")])))
    first_term = member["terms"][0]

    shown(UpdateSocialGroupMemberTerm(social_group_member_term_id=first_term["id"], term=SocialGroupMemberTermChange(
        end="1190/01/01")))
    term = shown(AppendSocialGroupMemberTerm(social_group_member_id=member["id"], term=SocialGroupMemberTermRow(
        role="副長", rank=2, start="1190/01/01")))
    with pytest.raises(ValueError, match="end"):
        UpdateSocialGroupMemberTerm(social_group_member_term_id=term["id"], term=SocialGroupMemberTermChange(
            end="1189/01/01")).result()

    history = shown(AppendSocialGroupMemberHistory(social_group_member_id=member["id"], history=SocialGroupMemberHistoryRow(
        kind="功", start="1191/01/01", description="盗賊を捕らえる")))
    changed = shown(UpdateSocialGroupMemberHistory(history_id=history["id"], history=SocialGroupMemberHistoryChange(
        kind="貸し")))

    with get_env_session() as s:
        record = s.get_one(SocialGroupMember, member["id"])
        assert {(row.id, row.role, row.end is None) for row in record.terms} == {
            (first_term["id"], "受付", False), (term["id"], "副長", True)}
        # 新しい所属の来歴は、所属の本人だけが知る
        assert [knower.knower_id for knower in record.histories[0].knowers] == [taro]
    assert (changed["kind"], changed["description"]) == ("貸し", "盗賊を捕らえる")

    shown(DeleteSocialGroupMemberTerm(social_group_member_term_id=term["id"]))
    shown(DeleteSocialGroupMemberHistory(history_id=history["id"]))
    with get_env_session() as s:
        record = s.get_one(SocialGroupMember, member["id"])
        assert ([row.id for row in record.terms], record.histories) == ([first_term["id"]], [])


def test_social_group_norm_character_rows(shown, world):
    taro, hanako = world.character_ids
    guild = _group(shown, "テストギルド")
    norm = shown(CommitSocialGroupNorm(SocialGroupNormCreateForm(
        social_group_id=guild["id"], text="依頼人の名を漏らさない", start="1180/01/01",
        characters=[SocialGroupNormCharacterRow(character_id=taro, fidelity="高", start="1185/01/01")])))
    taro_row = norm["characters"][0]

    appended = shown(AppendSocialGroupNormCharacter(social_group_norm_id=norm["id"], character=SocialGroupNormCharacterRow(
        character_id=hanako, start="1186/01/01")))
    with pytest.raises(ValueError, match="重なっている"):
        AppendSocialGroupNormCharacter(social_group_norm_id=norm["id"], character=SocialGroupNormCharacterRow(
            character_id=taro, start="1190/01/01")).result()
    changed = shown(UpdateSocialGroupNormCharacter(
        social_group_norm_character_id=appended["id"], character=SocialGroupNormCharacterChange(fidelity="低")))

    assert (changed["character_id"], changed["fidelity"]) == (hanako, "低")
    shown(DeleteSocialGroupNormCharacter(social_group_norm_character_id=appended["id"]))
    with get_env_session() as s:
        assert [row.id for row in s.get_one(SocialGroupNorm, norm["id"]).characters] == [taro_row["id"]]


def test_update_social_group_keeps_parent_rows_passed_with_ids(shown, world):
    guild = _group(shown, "テストギルド")
    church = _group(shown, "テスト教会")
    team = _group(shown, "テスト銀の牙", parents=[SocialGroupParentRow(
        parent_social_group_id=guild["id"], start="1180/01/01")])
    kept = team["parents"][0]

    updated = shown(UpdateSocialGroup(SocialGroupUpdateForm(id=team["id"], parents=[
        SocialGroupParentRow(parent_social_group_id=church["id"], start="1180/01/01"),
        SocialGroupParentRow.model_validate({**kept, "member_role": "冒険者"})])))

    rows = {row["parent_social_group_id"]: row for row in updated["parents"]}
    assert rows[guild["id"]]["id"] == kept["id"] and rows[guild["id"]]["member_role"] == "冒険者"


def _plot_id(episode_id: int) -> int:
    with get_env_session() as s:
        return s.get_one(Episode, episode_id).plot_id


def _plot_character_ids(plot_id: int) -> dict[int, tuple[int, bool]]:
    with get_env_session() as s:
        return {row.character_id: (row.id, row.mentioned)
                for row in s.scalars(select(PlotCharacter).where(PlotCharacter.plot_id == plot_id))}


def test_commit_plot_keeps_the_rows_of_characters_that_stay(shown, world):
    taro, hanako = world.character_ids
    plot_id = _plot_id(world.episode_id)
    before = _plot_character_ids(plot_id)

    shown(CommitPlot(PlotForm(id=plot_id, character_ids=[taro], mentioned_character_ids=[hanako])))

    after = _plot_character_ids(plot_id)
    assert after[taro] == before[taro]
    # 登場人物から名前だけ出る人物に移っても、行は作り直さない
    assert after[hanako] == (before[hanako][0], True)


def test_link_and_unlink_plot(shown, world):
    taro, hanako = world.character_ids
    guild = _group(shown, "テストギルド")
    parent = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの流れ", text="市が続く")))
    child = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの場面", text="太郎が来る",
                                      mentioned_character_ids=[taro])))
    mentioned_row = _plot_character_ids(child["id"])[taro][0]

    linked = shown(LinkPlot(plot_id=child["id"], character_ids=[taro], mentioned_character_ids=[hanako],
                            social_group_ids=[guild["id"]], parent_plot_ids=[parent["id"]]))

    assert (linked["character_ids"], linked["mentioned_character_ids"]) == ([taro], [hanako])
    assert (linked["social_group_ids"], linked["parent_plot_ids"]) == ([guild["id"]], [parent["id"]])
    # 名前だけ出る人物を登場人物に足すと、同じ行を登場人物の行に変える
    assert _plot_character_ids(child["id"])[taro] == (mentioned_row, False)
    with pytest.raises(ValueError, match="輪"):
        LinkPlot(plot_id=parent["id"], parent_plot_ids=[child["id"]]).result()

    unlinked = shown(UnlinkPlot(plot_id=child["id"], mentioned_character_ids=[hanako, taro], social_group_ids=[guild["id"]],
                                parent_plot_ids=[parent["id"]]))

    # 名前だけ出る人物として外しても、登場人物の行は残る
    assert (unlinked["character_ids"], unlinked["mentioned_character_ids"]) == ([taro], [])
    with get_env_session() as s:
        assert s.scalars(select(PlotSocialGroup).where(PlotSocialGroup.plot_id == child["id"])).all() == []
        assert s.scalars(select(PlotLink).where(PlotLink.child_plot_id == child["id"])).all() == []


def _event_character_ids(event_id: int) -> dict[int, int]:
    with get_env_session() as s:
        return {row.character_id: row.id
                for row in s.scalars(select(EventCharacter).where(EventCharacter.event_id == event_id))}


def test_event_character_links(shown, world):
    taro, hanako = world.character_ids
    before = _event_character_ids(world.event_id)

    unlinked = shown(UnlinkEventCharacters(event_id=world.event_id, character_ids=[hanako]))
    assert unlinked["character_ids"] == [taro]
    linked = shown(LinkEventCharacters(event_id=world.event_id, character_ids=[hanako, taro]))
    assert linked["character_ids"] == [taro, hanako]
    assert _event_character_ids(world.event_id)[taro] == before[taro]

    # 当事者を渡して直しても、残る人物の行は作り直さない
    kept = _event_character_ids(world.event_id)
    call(update_event, EventUpdateForm(id=world.event_id, character_ids=[hanako]))
    assert _event_character_ids(world.event_id) == {hanako: kept[hanako]}


def test_new_entrances_are_db_only():
    for entrance in ("character.update_parameter.UpdateCharacterParameter", "plot.link_plot.LinkPlot",
                     "event.link_event_characters.LinkEventCharacters",
                     "social_group.append_norm_character.AppendSocialGroupNormCharacter"):
        assert entrance in interface.DB_ENTRANCES
