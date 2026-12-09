"""群れの器。上下の輪・期間の重なり・領分の重なりの検査、群れがなくなったときに開いた行を閉じること、所属を閉じたときの結び。"""
import pytest

from data_access_logic.character.delete_character import DeleteCharacter
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.form import CharacterCreateForm
from data_access_logic.knowers import KnowerRow
from data_access_logic.social_group.commit_social_group import CommitSocialGroup
from data_access_logic.social_group.commit_social_group_member import CommitSocialGroupMember
from data_access_logic.social_group.commit_social_group_norm import CommitSocialGroupNorm
from data_access_logic.social_group.delete_social_group import DeleteSocialGroup
from data_access_logic.social_group.form import (
    SocialGroupCreateForm, SocialGroupMemberCreateForm, SocialGroupMemberUpdateForm, SocialGroupNormCreateForm,
    SocialGroupUpdateForm,
)
from data_access_logic.social_group.record import (
    SocialGroupMemberTermRow, SocialGroupNormCharacterRow, SocialGroupParentRow,
)
from data_access_logic.social_group.update_social_group import UpdateSocialGroup
from data_access_logic.social_group.update_social_group_member import UpdateSocialGroupMember
from db.schema import SocialGroupMember, SocialGroupNormCharacter, get_env_session


def _group(shown, name: str, **fields) -> dict:
    return shown(CommitSocialGroup(SocialGroupCreateForm(name=name, kind="組", **fields)))


def test_parents_reject_cycles_only_when_periods_meet(shown, world):
    guild = _group(shown, "テストギルド")
    team = _group(shown, "テスト銀の牙", parents=[SocialGroupParentRow(
        parent_social_group_id=guild["id"], member_role="冒険者", start="1180/01/01", end="1190/01/01")])
    assert team["parents"][0]["member_role"] == "冒険者"

    # チームの下にギルドを置くと、同じ時期には輪になる
    with pytest.raises(ValueError, match="輪"):
        UpdateSocialGroup(SocialGroupUpdateForm(id=guild["id"], parents=[SocialGroupParentRow(
            parent_social_group_id=team["id"], start="1185/01/01")])).result()
    # 時期が重ならなければ、どの時刻にも輪はできない
    later = shown(UpdateSocialGroup(SocialGroupUpdateForm(id=guild["id"], parents=[SocialGroupParentRow(
        parent_social_group_id=team["id"], start="1195/01/01")])))
    assert later["parents"][0]["parent_social_group_id"] == team["id"]


def test_same_parent_rows_must_not_overlap(shown, world):
    guild = _group(shown, "テストギルド")
    with pytest.raises(ValueError, match="期間が重なっている"):
        CommitSocialGroup(SocialGroupCreateForm(name="テスト赤の牙", kind="組", parents=[
            SocialGroupParentRow(parent_social_group_id=guild["id"], start="1180/01/01", end="1190/01/01"),
            SocialGroupParentRow(parent_social_group_id=guild["id"], start="1185/01/01")])).result()
    # 離反して戻る(間の空いた二つの行)はよい。別の親を同時に持つのもよい
    church = _group(shown, "テスト教団")
    team = _group(shown, "テスト赤の牙", parents=[
        SocialGroupParentRow(parent_social_group_id=guild["id"], start="1180/01/01", end="1185/01/01"),
        SocialGroupParentRow(parent_social_group_id=guild["id"], start="1190/01/01"),
        SocialGroupParentRow(parent_social_group_id=church["id"], start="1180/01/01")])
    assert len(team["parents"]) == 3


def test_territory_periods_must_not_overlap(shown, world):
    _group(shown, "テスト旧王国", territory_location_id=world.location_id, start="1100/01/01", end="1180/01/01")
    # 滅んだ国の後に起こった国は、同じ場所を領分にできる
    _group(shown, "テスト新王国", territory_location_id=world.location_id, start="1180/01/01")
    with pytest.raises(ValueError, match="領分"):
        CommitSocialGroup(SocialGroupCreateForm(name="テスト僭称国", kind="国", territory_location_id=world.location_id,
                                                start="1190/01/01")).result()


def test_ending_group_closes_open_rows(shown, world):
    taro, hanako = world.character_ids
    guild = _group(shown, "テストギルド")
    member = shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=guild["id"], character_id=taro, start="1185/01/01",
        terms=[SocialGroupMemberTermRow(role="受付", start="1185/01/01")])))
    norm = shown(CommitSocialGroupNorm(SocialGroupNormCreateForm(
        social_group_id=guild["id"], text="依頼人の名を漏らさない", start="1180/01/01",
        characters=[SocialGroupNormCharacterRow(character_id=taro, fidelity="高", start="1185/01/01")])))

    ended = shown(UpdateSocialGroup(SocialGroupUpdateForm(id=guild["id"], end="1199/01/01")))

    assert f"social_group_member id={member['id']}" in ended["closed"]
    assert f"social_group_norm id={norm['id']}" in ended["closed"]
    with get_env_session() as s:
        row = s.get_one(SocialGroupMember, member["id"])
        assert str(row.end).startswith("1199") and str(row.terms[0].end).startswith("1199")


def test_closing_member_reports_open_bindings(shown, world):
    taro, hanako = world.character_ids
    guild = _group(shown, "テストギルド")
    member = shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=guild["id"], character_id=hanako, start="1185/01/01",
        knowers=[KnowerRow(knower_id=taro, start="1186/01/01")])))
    assert [knower["knower_id"] for knower in member["knowers"]] == [taro]
    norm = shown(CommitSocialGroupNorm(SocialGroupNormCreateForm(
        social_group_id=guild["id"], text="抜けても依頼人の名を漏らさない",
        characters=[SocialGroupNormCharacterRow(character_id=hanako, start="1185/01/01")])))

    left = shown(UpdateSocialGroupMember(SocialGroupMemberUpdateForm(id=member["id"], end="1195/01/01")))

    with get_env_session() as s:
        binding_id = s.query(SocialGroupNormCharacter.id).filter_by(social_group_norm_id=norm["id"]).scalar()
    assert left["open_bindings"] == [binding_id]


def test_bindings_of_same_character_must_not_overlap(shown, world):
    taro, _ = world.character_ids
    guild = _group(shown, "テストギルド")
    with pytest.raises(ValueError, match="結びの行の期間"):
        CommitSocialGroupNorm(SocialGroupNormCreateForm(social_group_id=guild["id"], text="掟", characters=[
            SocialGroupNormCharacterRow(character_id=taro, fidelity="低", start="1180/01/01"),
            SocialGroupNormCharacterRow(character_id=taro, fidelity="高", start="1185/01/01")])).result()


def test_deleting_character_and_group_removes_their_rows(shown, world):
    jiro = shown(CommitCharacter(CharacterCreateForm(name="テスト次郎", text="テスト次郎の説明")))["id"]
    guild = _group(shown, "テストギルド")
    team = _group(shown, "テスト銀の牙", parents=[SocialGroupParentRow(parent_social_group_id=guild["id"])])
    shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(social_group_id=team["id"], character_id=jiro,
                                                              start="1185/01/01")))
    shown(CommitSocialGroupNorm(SocialGroupNormCreateForm(
        social_group_id=team["id"], text="仲間を見捨てない",
        characters=[SocialGroupNormCharacterRow(character_id=jiro, start="1185/01/01")])))

    shown(DeleteCharacter(character_id=jiro))
    with get_env_session() as s:
        assert s.query(SocialGroupMember).filter_by(character_id=jiro).count() == 0
        assert s.query(SocialGroupNormCharacter).filter_by(character_id=jiro).count() == 0

    # 親として指されている群れも消せる(指している行が一緒に消える)
    shown(DeleteSocialGroup(social_group_id=guild["id"]))


def test_moving_group_end_earlier_shortens_closed_rows(shown, world):
    taro, _ = world.character_ids
    guild = _group(shown, "テストギルド")
    member = shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=guild["id"], character_id=taro, start="1185/01/01")))
    shown(UpdateSocialGroup(SocialGroupUpdateForm(id=guild["id"], end="1199/01/01")))

    earlier = shown(UpdateSocialGroup(SocialGroupUpdateForm(id=guild["id"], end="1195/01/01")))

    assert f"social_group_member id={member['id']}" in earlier["closed"]
    with get_env_session() as s:
        assert str(s.get_one(SocialGroupMember, member["id"]).end).startswith("1195")


def test_committing_ended_group_closes_its_parents(shown, world):
    guild = _group(shown, "テストギルド")
    gone = _group(shown, "テスト滅んだ組", start="1100/01/01", end="1180/01/01",
                  parents=[SocialGroupParentRow(parent_social_group_id=guild["id"], start="1100/01/01")])
    assert gone["parents"][0]["end"] is not None and len(gone["closed"]) == 1


def test_open_bindings_skip_bindings_starting_after_leaving(shown, world):
    _, hanako = world.character_ids
    guild = _group(shown, "テストギルド")
    member = shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=guild["id"], character_id=hanako, start="1185/01/01")))
    shown(CommitSocialGroupNorm(SocialGroupNormCreateForm(
        social_group_id=guild["id"], text="後の掟",
        characters=[SocialGroupNormCharacterRow(character_id=hanako, start="1196/01/01")])))

    left = shown(UpdateSocialGroupMember(SocialGroupMemberUpdateForm(id=member["id"], end="1195/01/01")))

    assert left["open_bindings"] == []
