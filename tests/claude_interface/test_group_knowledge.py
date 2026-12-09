"""人物役に渡る群れ。住人としての所属、上の群れへのみなし所属(領分に住んでいるときだけ)、結びのあるルールと守り具合、
所属を知る相手、属していない群れで縛られているルール、外から知っている群れ。"""
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.form import CharacterCreateForm
from data_access_logic.character.read_knowledge import ReadKnowledge
from data_access_logic.knowers import KnowerRow
from data_access_logic.social_group.commit_social_group import CommitSocialGroup
from data_access_logic.social_group.commit_social_group_member import CommitSocialGroupMember
from data_access_logic.social_group.commit_social_group_norm import CommitSocialGroupNorm
from data_access_logic.social_group.form import (
    SocialGroupCreateForm, SocialGroupMemberCreateForm, SocialGroupNormCreateForm,
)
from data_access_logic.social_group.membership import ALWAYS, NEVER, UNLESS_REASON, compliance
from data_access_logic.social_group.record import (
    SocialGroupMemberTermRow, SocialGroupNormCharacterRow, SocialGroupParentRow,
)

TIME = "1200/04/01"


def _group(shown, name: str, kind: str = "組", **fields) -> dict:
    return shown(CommitSocialGroup(SocialGroupCreateForm(name=name, kind=kind, **fields)))


def _groups(knowledge: dict) -> dict[str, dict]:
    return {group["名前"]: group for group in knowledge["属する群れ"]}


def test_compliance_table():
    assert compliance(None, None) == UNLESS_REASON
    assert compliance("並", "高") == ALWAYS
    assert compliance("必", "無") == UNLESS_REASON
    assert compliance("無", "無") == NEVER


def test_actor_sees_groups_roles_and_bound_norms(shown, world):
    taro, hanako = world.character_ids
    town = _group(shown, "テスト都の民", kind="都市", territory_location_id=world.location_id, text="都に住む者たち")
    village = _group(shown, "テスト村の衆", kind="村", territory_location_id=world.neighbor_id, text="村に住む者たち")
    family = _group(shown, "テスト家", kind="家", text="都の古い家", parents=[
        SocialGroupParentRow(parent_social_group_id=town["id"], member_role="町衆", start="1170/01/01"),
        SocialGroupParentRow(parent_social_group_id=village["id"], member_role="本家筋", start="1170/01/01")])
    shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=family["id"], character_id=taro, start="1170/01/01",
        terms=[SocialGroupMemberTermRow(role="長男", rank=2, start="1170/01/01")],
        knowers=[KnowerRow(knower_id=hanako, start="1180/01/01")])))
    shown(CommitSocialGroupNorm(SocialGroupNormCreateForm(
        social_group_id=family["id"], text="家の名を汚さない", enforcement="並", sanction="勘当",
        characters=[SocialGroupNormCharacterRow(character_id=taro, fidelity="高", text="父に恩がある",
                                                start="1180/01/01")])))
    # 結びの無いルールは掛からない
    shown(CommitSocialGroupNorm(SocialGroupNormCreateForm(social_group_id=family["id"], text="結びの無い掟")))

    knowledge = shown(ReadKnowledge(character_id=taro, time=TIME))
    groups = _groups(knowledge)

    assert groups["テスト家"]["自分の役"] == ["長男"] and groups["テスト家"]["序列(1 が頭)"] == 2
    [norm] = groups["テスト家"]["縛られているルール"]
    assert (norm["決まり"], norm["守り具合"], norm["受け止め方"]) == ("家の名を汚さない", ALWAYS, "父に恩がある")
    # 都に住んでいるので都の住人。家から都へのみなしの役も持つ
    assert set(groups["テスト都の民"]["自分の役"]) == {"住人", "町衆"}
    # 村には住んでいないので、家が村の下にあっても村には入らない
    assert "テスト村の衆" not in groups

    # 所属の知る相手(花子)には太郎の家の所属が見えるが、みなしの役も入口の所属の行で決まる
    seen = next(character for character in shown(ReadKnowledge(character_id=hanako, time=TIME))["知っている人物"]
                if character["名前"] == "テスト太郎")
    assert "テスト家: 長男" in seen["所属"]
    assert "テスト都の民: 住人" in seen["所属"]


def test_membership_unknown_without_knower(shown, world):
    taro, hanako = world.character_ids
    secret = _group(shown, "テスト影の組", text="裏の稼ぎ")
    shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=secret["id"], character_id=hanako, start="1180/01/01",
        terms=[SocialGroupMemberTermRow(role="密偵", start="1180/01/01")])))
    # 太郎は花子を知っているが、所属の知る相手ではない
    seen = next(character for character in shown(ReadKnowledge(character_id=taro, time=TIME))["知っている人物"]
                if character["名前"] == "テスト花子")
    assert all("テスト影の組" not in group for group in seen["所属"])


def test_bound_outside_and_known_faces(shown, world):
    taro, _ = world.character_ids
    jiro = shown(CommitCharacter(CharacterCreateForm(name="テスト次郎", text="テスト次郎の説明")))["id"]
    old_band = _group(shown, "テスト旧一味", text="昔の仲間")
    shown(CommitSocialGroupNorm(SocialGroupNormCreateForm(
        social_group_id=old_band["id"], text="仲間を売らない", enforcement="必",
        characters=[SocialGroupNormCharacterRow(character_id=taro, fidelity="低", start="1185/01/01")])))
    _group(shown, "テスト影の組", public_name="テスト互助の組", public_text="年寄りの寄り合い",
           known_location_id=world.location_id, text="裏の稼ぎ")

    knowledge = shown(ReadKnowledge(character_id=taro, time=TIME))

    [outside] = knowledge["属していない群れのルールで、縛られているもの"]
    assert (outside["決まり"], outside["守り具合"]) == ("仲間を売らない", UNLESS_REASON)
    faces = {face["名前"]: face for face in knowledge["知っている群れ(外から)"]}
    assert faces["テスト互助の組"]["姿"] == "年寄りの寄り合い"
    assert "テスト影の組" not in str(knowledge)
    assert jiro
