"""人物役に渡る群れ。住人としての所属、上の群れへのみなし所属(領分に住んでいるときだけ)、結びのあるルールと守り具合、
所属を知る相手、属していない群れで縛られているルール、外から知っている群れ。"""
from data_access_logic.character.add_knower import AddKnower
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.form import CharacterCreateForm
from data_access_logic.character.read_knowledge import ReadKnowledge
from data_access_logic.episode.apply_outcomes import ApplyOutcomes
from data_access_logic.episode.outcomes import CharacterOutcome
from data_access_logic.knowers import KnowerRow
from data_access_logic.social_group.commit_social_group import CommitSocialGroup
from data_access_logic.social_group.commit_social_group_member import CommitSocialGroupMember
from data_access_logic.social_group.commit_social_group_norm import CommitSocialGroupNorm
from data_access_logic.social_group.commit_social_group_tie import CommitSocialGroupTie
from data_access_logic.social_group.list_social_groups import ListSocialGroups
from data_access_logic.social_group.commit_social_group_view import CommitSocialGroupView
from data_access_logic.social_group.form import (
    SocialGroupCreateForm, SocialGroupMemberCreateForm, SocialGroupNormCreateForm, SocialGroupTieCreateForm,
    SocialGroupViewCreateForm,
)
from data_access_logic.social_group.membership import ALWAYS, NEVER, UNLESS_REASON, compliance
from data_access_logic.social_group.record import (
    SocialGroupMemberTermRow, SocialGroupNormCharacterRow, SocialGroupParentRow,
)
from db.schema import Story, get_env_session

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


def test_direct_role_hides_lower_roles_and_shows_children(shown, world):
    taro, hanako = world.character_ids
    guard = _group(shown, "テスト警備隊", text="町の番")
    day = _group(shown, "テスト昼の隊", text="昼の番",
                 parents=[SocialGroupParentRow(parent_social_group_id=guard["id"], member_role="隊員")])
    _group(shown, "テスト夜警", text="夜の番", parents=[SocialGroupParentRow(parent_social_group_id=guard["id"], member_role="隊員")])
    for group in (guard, day):
        shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
            social_group_id=group["id"], character_id=taro, start="1170/01/01",
            terms=[SocialGroupMemberTermRow(role="隊長", rank=1, start="1170/01/01")])))
    shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=day["id"], character_id=hanako, start="1170/01/01",
        terms=[SocialGroupMemberTermRow(role="調べ係", start="1170/01/01")])))

    taro_groups = _groups(shown(ReadKnowledge(character_id=taro, time=TIME)))
    # じかに隊長なので、昼の隊からたどった「隊員」は付かない。じかに属する群れには下の群れが出る
    assert taro_groups["テスト警備隊"]["自分の役"] == ["隊長"]
    assert taro_groups["テスト警備隊"]["下の群れ"] == ["テスト昼の隊: 隊員", "テスト夜警: 隊員"]
    assert taro_groups["テスト昼の隊"]["下の群れ"] == []

    hanako_groups = _groups(shown(ReadKnowledge(character_id=hanako, time=TIME)))
    # 下の群れから入っただけの人物は、上の群れの役をみなしで持ち、上の群れの下の群れは出ない
    assert hanako_groups["テスト警備隊"]["自分の役"] == ["隊員"]
    assert hanako_groups["テスト警備隊"]["下の群れ"] == []


def test_tie_without_start_reaches_its_knowers(shown, world):
    taro, hanako = world.character_ids
    ours = _group(shown, "テスト甲組", text="港の組")
    theirs = _group(shown, "テスト乙組", text="坂の組")
    for character_id in (taro, hanako):
        shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
            social_group_id=ours["id"], character_id=character_id, start="1170/01/01")))
    # 線の始まりは空(前からある)。いつ知ったかは知る相手の行で決まる
    shown(CommitSocialGroupTie(SocialGroupTieCreateForm(
        social_group_1_id=ours["id"], social_group_2_id=theirs["id"], relation="縄張り争い", stance="敵",
        knowers=[KnowerRow(knower_id=taro, start="1180/01/01")])))

    assert _groups(shown(ReadKnowledge(character_id=taro, time=TIME)))["テスト甲組"]["ほかの群れとの線"] == [
        "テスト乙組: 縄張り争い(敵)"]
    assert _groups(shown(ReadKnowledge(character_id=hanako, time=TIME)))["テスト甲組"]["ほかの群れとの線"] == []


def test_add_knower_to_a_membership(shown, world):
    taro, hanako = world.character_ids
    night = _group(shown, "テスト夜回り", text="夜の番")
    member = shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=night["id"], character_id=hanako, start="1180/01/01",
        terms=[SocialGroupMemberTermRow(role="隊員", start="1180/01/01")])))

    def seen() -> list[str]:
        return next(character for character in shown(ReadKnowledge(character_id=taro, time=TIME))["知っている人物"]
                    if character["名前"] == "テスト花子")["所属"]

    # 名乗られたなどで知ったときだけ、知る相手を一人足す
    assert "テスト夜回り: 隊員" not in seen()
    shown(AddKnower(table="social_group_member", row_id=member["id"], knower=KnowerRow(knower_id=taro, start="1190/01/01")))
    assert "テスト夜回り: 隊員" in seen()


def test_list_groups_from_a_chapter_sees_the_work_groups(shown, world):
    with get_env_session() as s:
        chapter = Story(name="テスト章", text="", parent_story_id=world.story_id)
        s.add(chapter)
        s.commit()
        chapter_id = chapter.id
    work_group = _group(shown, "テスト作品の組", story_id=world.story_id, text="作品全体の組")
    chapter_group = _group(shown, "テスト章の組", story_id=chapter_id, text="章だけの組")

    # 章から引けば親の作品の群れも、作品から引けば章の群れも当たる
    assert {work_group["id"], chapter_group["id"]} <= {row["id"] for row in shown(ListSocialGroups(story_id=chapter_id))}
    assert {work_group["id"], chapter_group["id"]} <= {row["id"] for row in shown(ListSocialGroups(story_id=world.story_id))}


def test_apply_outcomes_turns_learned_group_names_into_views(shown, world):
    taro, hanako = world.character_ids
    night = _group(shown, "テスト夜回り組", story_id=world.story_id, public_name="テスト夜の番", text="夜の番",
                   public_text="夜の港を回る番")
    shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=night["id"], character_id=hanako, start="1180/01/01")))

    result = shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[
        CharacterOutcome(character_id=taro, learned=["テスト夜の番"]),
        CharacterOutcome(character_id=hanako, learned=["テスト夜回り組"])]))

    # 外から知った太郎には見方の行が足され、成員の花子には足されない。どちらも skipped には出ない
    assert result["learned"] == ["テスト太郎: テスト夜の番(群れ)"]
    assert not any("テスト夜" in line for line in result["skipped"])
    faces = {face["名前"]: face for face in shown(ReadKnowledge(character_id=taro, time="1200/04/02"))["知っている群れ(外から)"]}
    assert faces["テスト夜の番"]["間柄"] == "話で知った"


def test_apply_outcomes_renames_a_group_known_by_another_name(shown, world):
    taro, _ = world.character_ids
    shadow = _group(shown, "テスト呼び名替えの組", story_id=world.story_id, public_name="テスト呼び名替えの表の名",
                    text="裏の組")
    shown(CommitSocialGroupView(SocialGroupViewCreateForm(
        character_id=taro, social_group_id=shadow["id"], called="テスト呼び名替えの前の名", relation="噂に聞く",
        text="波止場裏で人を助けている", start="1190/01/01")))

    result = shown(ApplyOutcomes(episode_id=world.episode_id, outcomes=[
        CharacterOutcome(character_id=taro, learned=["テスト呼び名替えの組"])]))

    # 別の呼び名で知っていた群れは、話の時刻から本当の名で知り(表の名でなく)、見方の間柄と姿はそのまま続く。話の前は前の呼び名のまま
    assert result["learned"] == ["テスト太郎: テスト呼び名替えの組(群れ)"]
    after = {face["名前"]: face for face in shown(ReadKnowledge(character_id=taro, time="1200/04/02"))["知っている群れ(外から)"]}
    assert after["テスト呼び名替えの組"]["間柄"] == "噂に聞く"
    before = {face["名前"] for face in shown(ReadKnowledge(character_id=taro, time="1195/01/01"))["知っている群れ(外から)"]}
    assert before == {"テスト呼び名替えの前の名"}
