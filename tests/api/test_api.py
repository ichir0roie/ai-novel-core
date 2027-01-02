"""GUI の API(`gui/api/app.py`)。エンドポイントごとに、なるべく多くの値を渡す一件を通す。"""
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from db.stamp import Stamp
from gui.api import app as api_app
from gui.api.app import app
from db.schema import (
    Character, CharacterRelation, CharacterSkill, Episode, Event, Idea, Location, Plot, PlotCharacter, SocialGroup,
    SocialGroupMember, SocialGroupMemberTerm, SocialGroupParent, SocialGroupTie, Story, get_env_session,
)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    health = response.json()
    assert health["dialect"] == "postgresql"


def test_warm_up(client):
    response = client.get("/api/warm_up")

    assert response.status_code == 204
    assert response.content == b""


def test_table_counts(client, world):
    response = client.get("/api/table_counts")

    assert response.status_code == 200
    counts = response.json()["counts"]
    assert set(counts) == {"story", "episode", "plot", "foreshadowing", "character", "character_relation", "character_skill", "character_motivation", "event", "location", "idea",
                           "meme", "oracle", "style_preference", "custom_stamp",
                           "social_group", "social_group_member", "social_group_norm", "social_group_tie", "social_group_view"}
    assert counts["story"] >= 1


def test_list_records(client, world):
    response = client.get("/api/tables/episode/records", params={
        "q": "テスト第一話", "limit": 10, "offset": 0, "sort": "start", "order": "desc",
        "story_id": world.story_id, "location_id": world.location_id})

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["limit"], body["offset"]) == (1, 10, 0)
    item = body["items"][0]
    assert item["id"] == world.episode_id
    # 本文の列(話はプロット・本文の順)は外し、空でない最初の列の頭を preview に出す
    assert item["preview"] == "市で出会う"
    assert "plot_text" not in item and "main_text" not in item and "summary_text" not in item
    assert body["labels"]["story_id"] == {str(world.story_id): "テスト作品"}
    assert set(body["labels"]["character_ids"]) == {str(id_) for id_ in world.character_ids}


def test_lists_do_not_read_episode_texts(client, world):
    """本文は一覧・見渡しで使わない。列ごと読むと、話の数だけ遅くなる。"""
    statements: list[str] = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    with get_env_session() as s:
        engine = s.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        assert client.get("/api/tables/episode/records", params={"story_id": world.story_id}).status_code == 200
        assert client.get("/api/overview", params={"story_id": world.story_id}).status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert statements
    assert not [statement for statement in statements if "main_text" in statement.split("FROM", 1)[0]]


def test_list_options(client, world):
    response = client.get("/api/tables/idea/options", params={
        "q": "テスト魔導", "limit": 5, "ids": [world.idea_id, world.child_idea_id]})

    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["id"] for item in items] == [world.idea_id, world.child_idea_id]
    assert [item["parent_id"] for item in items] == [None, world.idea_id]


def test_create_record(client, world):
    response = client.post("/api/tables/character/records", json={
        "name": "API の人", "text": "API から足した人物", "kind": "人物", "main_character": True,
        "location_id": world.location_id, "start": "1181/02/03",
        "end": "1255/06/07",
        "parameters": [{"start": "1181/02/03", "family_name": "東雲", "sex": "女", "height": 162.5,
                        "build": "中背", "first_person": "わたくし", "second_person": "貴方", "third_person": "彼の方",
                        "tone": "上品", "dialect": "都言葉", "sincerity": "高", "curiosity": "必", "proactivity": "並",
                        "cooperativeness": "低", "sociability": "無", "emotional_expression": "並",
                        "self_esteem": "高", "self_efficacy": "並", "stress_resilience": "低",
                        "flexibility_of_values": "高", "sensitivity": "並", "imagination": "高"}],
        "histories": [{"start": 1200, "description": "都の役所に勤める"}]})

    assert response.status_code == 201
    body = response.json()
    record = body["record"]
    assert (record["name"], record["text"]) == ("API の人", "API から足した人物")
    assert (record["start"], record["end"]) == ("1181/02/03 00:00:00", "1255/06/07 00:00:00")
    assert record["parameters"][0]["curiosity"] == "必"
    assert record["locations"][0]["location_id"] == world.location_id
    assert record["histories"][0]["description"] == "都の役所に勤める"
    assert body["label"] == "API の人"


def test_get_record(client, world):
    response = client.get(f"/api/tables/episode/records/{world.episode_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["record"]["id"] == world.episode_id
    assert body["record"]["character_ids"] == world.character_ids
    assert body["label"] == "テスト第一話"
    assert body["labels"]["character_ids"][str(world.character_ids[0])] == "テスト太郎"
    # 話の時期・場所に重なる出来事
    event_ids = [item["id"] for item in body["related"]["context"]["event"]["items"]]
    assert world.event_id in event_ids


def test_update_record(client, world):
    response = client.patch(f"/api/tables/event/records/{world.child_event_id}", json={
        "name": "API で直した取引", "time": "1200/04/01 16:30:00", "text": "API で直した", "hidden": True,
        "parent_event_id": world.event_id, "location_id": world.neighbor_id,
        "end": "1200/04/01 18:00:00", "character_ids": world.character_ids})

    assert response.status_code == 200
    record = response.json()["record"]
    assert (record["name"], record["text"]) == ("API で直した取引", "API で直した")
    assert (record["time"], record["end"]) == ("1200/04/01 16:30:00", "1200/04/01 18:00:00")
    assert (record["hidden"], record["parent_event_id"], record["location_id"]) == (True, world.event_id,
                                                                                    world.neighbor_id)
    assert record["character_ids"] == world.character_ids


def _patch_plot(client, world, plot_text: str, headers: dict[str, str] | None = None):
    """話のプロットの文を、プロットの表の口で書く(話の口はプロットを書かない)。"""
    with get_env_session() as s:
        plot_id = s.get_one(Episode, world.episode_id).plot_id
    return client.patch(f"/api/tables/plot/records/{plot_id}", json={"text": plot_text}, headers=headers or {})


def test_episode_records_do_not_write_its_plot(client, world):
    response = client.patch(f"/api/tables/episode/records/{world.episode_id}", json={"plot_text": "話の口で書くプロット"})

    assert response.status_code == 400


def test_plot_is_written_by_the_author_writers(client, world, monkeypatch: pytest.MonkeyPatch):
    """プロットの本文は、画面からも web のセッションからも書ける。"""
    assert _patch_plot(client, world, "画面で書いたプロット").status_code == 200

    monkeypatch.setattr(api_app, "_API_KEYS", {"gui": "gui-key", "web": "web-key"})
    assert _patch_plot(client, world, "画面の鍵で書いたプロット", {"x-novel-api-key": "gui-key"}).status_code == 200
    assert _patch_plot(client, world, "web が書いたプロット", {"x-novel-api-key": "web-key"}).status_code == 200


def test_run_unknown_entrance(client):
    response = client.post("/api/interface/story.no_such.NoSuch", json={"args": {}})

    assert response.status_code == 404


def test_run_entrance(client, world):
    response = client.post("/api/interface/story.start_story.StartStory", json={
        "args": {"story_id": world.story_id, "time": "1200/04/02", "episodes": 5, "count": 3, "reach": 30,
                 "levels": 2}})

    assert response.status_code == 200
    body = response.json()
    assert body["entrance"] == "story.start_story.StartStory"
    result = body["result"]
    assert result["time"] == "1200/04/02 23:59:59"
    assert [episode["id"] for episode in result["episodes"]] == [world.episode_id]
    assert result["cast"] is not None
    assert result["brief"] is not None


def test_run_claude_entrance(client, world):
    response = client.post("/api/interface/event.commit_event.CommitEvent", json={"args": {}})

    assert response.status_code == 403


def test_maps(client, world):
    response = client.get("/api/maps")

    assert response.status_code == 200
    body = response.json()
    planet_map = next(planet_map for planet_map in body["planets"] if planet_map["planet"]["id"] == world.planet_id)
    assert {point["id"] for point in planet_map["points"]} == {world.location_id, world.neighbor_id}
    assert [shape["id"] for shape in planet_map["shapes"]] == [world.neighbor_id]
    assert body["categories"]
    assert body["bearings"]


def test_relations(client, world):
    response = client.get("/api/relations")

    assert response.status_code == 200
    body = response.json()
    characters = {character["id"]: character for character in body["characters"]}
    assert characters[world.character_ids[0]]["sex"] == "男"
    assert characters[world.character_ids[0]]["start"] == 1170
    relation = next(relation for relation in body["relations"] if relation["id"] == world.relation_id)
    assert (relation["relation"], relation["text"], relation["start"]) == ("幼なじみ", "同じ通りで育った", 1175)
    assert body["colors"]


def test_character_locations(client, world):
    response = client.get("/api/character_locations")

    assert response.status_code == 200
    locations = response.json()["locations"]
    assert all(locations[str(character_id)] == world.location_id for character_id in world.character_ids)


def test_character_locations_at_time(client, world):
    # 居場所は 1170/01/01 から、没年は 1260/01/01
    def located(time: str) -> set[str]:
        response = client.get("/api/character_locations", params={"time": time})
        assert response.status_code == 200
        return set(response.json()["locations"]) & {str(character_id) for character_id in world.character_ids}

    assert located("1200/01/01") == {str(character_id) for character_id in world.character_ids}
    assert located("1169/12/31") == set()
    assert located("1260/01/01") == set()


def test_batch(client, world):
    response = client.post("/api/batch", json={"paths": [
        f"/api/tables/episode/records/{world.episode_id}",
        f"/api/tables/idea/options?q=テスト魔導&ids={world.idea_id}",
        "/api/tables/no_such_table/records"]})

    assert response.status_code == 200
    record, options, unknown = response.json()["responses"]
    assert (record["status"], record["body"]["record"]["id"]) == (200, world.episode_id)
    assert (options["status"], [item["id"] for item in options["body"]["items"]]) == (200, [world.idea_id])
    assert unknown["status"] == 404 and "detail" in unknown["body"]


def test_batch_rejects_other_paths(client):
    for path in ["/api/batch", "https://example.com/api/table_counts", "/docs"]:
        response = client.post("/api/batch", json={"paths": [path]})

        assert response.status_code == 400, path


def test_chapter_groups(client):
    with get_env_session() as s:
        work = Story(name="相関の作品", text="")
        s.add(work)
        s.flush()
        chapter, other = (Story(name=name, text="", parent_story_id=work.id, display_order=order)
                          for name, order in (("一章", 1), ("二章", 2)))
        s.add_all([chapter, other])
        s.flush()
        head, arm, rookie, outsider, absent, elder = (Character(name=name, text="", kind="人物")
                                                      for name in ("頭", "腕", "新入り", "外の人", "出ない組員", "会の長"))
        s.add_all([head, arm, rookie, outsider, absent, elder])
        s.flush()
        s.add(Plot(story_id=chapter.id, name="一話", text="", start="1200/04/01", end="1200/04/10",
                   plot_characters=[PlotCharacter(character_id=head.id), PlotCharacter(character_id=arm.id),
                                    PlotCharacter(character_id=outsider.id),
                                    PlotCharacter(character_id=rookie.id, mentioned=True)]))
        # 群れは作品の木の一番上の作品に置く
        org, branch, rival, lonely, league, watch, patron = (
            SocialGroup(name=name, kind="組", story_id=work.id, text="")
            for name in ("裏の組", "腕の組", "表の組", "誰もいない組", "組の会", "見張りの組", "表の組の元締め"))
        s.add_all([org, branch, rival, lonely, league, watch, patron])
        s.flush()
        branch.parents = [SocialGroupParent(parent_social_group_id=org.id, member_role="腕の者")]
        # 章の人物のいない群れも、出す群れと上下・線でつながれば関連の群れとして出し、その上の群れもたどる
        watch.parents = [SocialGroupParent(parent_social_group_id=org.id)]
        rival.parents = [SocialGroupParent(parent_social_group_id=patron.id)]
        s.add_all([SocialGroupTie(social_group_1_id=org.id, social_group_2_id=rival.id, relation="縄張り争い", stance="敵"),
                   # 章の前に切れた線は使わない
                   SocialGroupTie(social_group_1_id=lonely.id, social_group_2_id=org.id, relation="昔の取引",
                                  end="1199/01/01")])
        # 章にじかに置いた群れは、章の人物も線も無くても出す。章の前になくなった群れは出さない
        own, gone = (SocialGroup(name=name, kind="組", story_id=chapter.id, text="", end=end)
                     for name, end in (("章だけの組", None), ("昔の組", "1199/01/01")))
        s.add_all([own, gone])
        s.flush()
        # 章の人物がじかにいなくても、上の群れは木の頭として出す
        org.parents = [SocialGroupParent(parent_social_group_id=league.id)]

        def member(character: Character, group: SocialGroup, role: str, rank: int | None = None,
                   **columns) -> SocialGroupMember:
            return SocialGroupMember(social_group_id=group.id, character_id=character.id, start="1190/01/01",
                                     terms=[SocialGroupMemberTerm(role=role, rank=rank, start="1190/01/01")], **columns)

        s.add_all([
            member(head, org, "頭", rank=1),
            member(rookie, org, "下っ端", rank=3),
            member(absent, org, "帳の頭"),
            member(arm, branch, "頭"),
            # 章の前に抜けた所属は使わない
            member(outsider, rival, "元組員", end="1199/01/01"),
            # 章の人物のいない群れは出さない
            member(absent, lonely, "番"),
            member(elder, league, "長"),
        ])
        s.commit()
        ids = {"chapter": chapter.id, "other": other.id, "org": org.id, "head": head.id, "arm": arm.id,
               "rookie": rookie.id, "outsider": outsider.id, "absent": absent.id,
               "branch": branch.id, "league": league.id, "elder": elder.id, "rival": rival.id, "watch": watch.id,
               "patron": patron.id, "lonely": lonely.id, "own": own.id}

    response = client.get("/api/chapter_groups", params={"story_id": ids["chapter"]})

    assert response.status_code == 200
    body = response.json()
    assert body["chapter"]["name"] == "一章"
    assert [chapter["id"] for chapter in body["chapters"]] == [ids["chapter"], ids["other"]]
    assert (body["start"], body["end"]) == ("1200/04/01 00:00:00", "1200/04/10 00:00:00")
    roles = {group["group_id"]: {member["character_id"]: member["role"] for member in group["members"]}
             for group in body["groups"]}
    assert roles == {
        ids["org"]: {ids["head"]: "頭", ids["rookie"]: "下っ端", ids["absent"]: "帳の頭"},
        ids["branch"]: {ids["arm"]: "頭"},
        ids["league"]: {ids["elder"]: "長"},
        ids["rival"]: {}, ids["watch"]: {}, ids["patron"]: {}, ids["own"]: {}}
    related = {group["group_id"]: group["related"] for group in body["groups"]}
    assert {group_id for group_id, flag in related.items() if flag} == {ids["rival"], ids["watch"], ids["patron"]}
    ties = {group["group_id"]: [{key: value for key, value in tie.items() if key != "tie_id"} for tie in group["ties"]]
            for group in body["groups"]}
    assert ties[ids["org"]] == [{"group_id": ids["rival"], "relation": "縄張り争い", "stance": "敵", "own": True}]
    assert ties[ids["rival"]] == [{"group_id": ids["org"], "relation": "縄張り争い", "stance": "敵", "own": False}]
    assert ties[ids["branch"]] == []
    ranks = {member["character_id"]: member["rank"] for group in body["groups"] for member in group["members"]}
    assert (ranks[ids["head"]], ranks[ids["rookie"]], ranks[ids["absent"]]) == (1, 3, None)
    parents = {group["group_id"]: group["parents"] for group in body["groups"]}
    assert parents[ids["branch"]] == [{"parent_group_id": ids["org"], "member_role": "腕の者"}]
    assert parents[ids["org"]] == [{"parent_group_id": ids["league"], "member_role": None}]
    assert parents[ids["league"]] == []
    characters = {character["id"]: character for character in body["characters"]}
    # どの群れにも属さない章の人物は出さない
    assert ids["outsider"] not in characters
    assert (characters[ids["head"]]["appears"], characters[ids["head"]]["mentioned"]) == (True, False)
    assert (characters[ids["rookie"]]["appears"], characters[ids["rookie"]]["mentioned"]) == (False, True)
    assert (characters[ids["absent"]]["appears"], characters[ids["absent"]]["mentioned"]) == (False, False)


def test_filter_by_chapter(client):
    with get_env_session() as s:
        work = Story(name="絞り込みの作品", text="")
        s.add(work)
        s.flush()
        chapter, other = (Story(name=name, text="", parent_story_id=work.id) for name in ("一章", "二章"))
        s.add_all([chapter, other])
        s.flush()
        lead, friend, named, stranger = (Character(name=name, text="", kind="人物", story_id=work.id)
                                         for name in ("主役", "友", "名前だけの人", "二章の人"))
        inn, tower = (Location(name=name, text="", kind="建物", story_id=work.id) for name in ("宿", "塔"))
        idea = Idea(name="術", text="", kind="魔法", story_id=work.id)
        s.add_all([lead, friend, named, stranger, inn, tower, idea])
        s.flush()
        plot = Plot(story_id=chapter.id, name="一話", text="", start="1200/04/01", end="1200/04/10", location_id=inn.id,
                    plot_characters=[PlotCharacter(character_id=lead.id), PlotCharacter(character_id=friend.id),
                                     PlotCharacter(character_id=named.id, mentioned=True)])
        later = Plot(story_id=other.id, name="二話", text="", start="1201/04/01", location_id=tower.id,
                     plot_characters=[PlotCharacter(character_id=stranger.id)])
        within, after = (Event(name=name, text="", time=time) for name, time in (("章の中", "1200/04/05"), ("章の後", "1200/05/01")))
        pair, apart = (CharacterRelation(character_1_id=lead.id, character_2_id=other_id, relation="友", text="")
                       for other_id in (friend.id, stranger.id))
        skill, outside = (CharacterSkill(character_id=id_, name="剣術", text="") for id_ in (lead.id, stranger.id))
        s.add_all([plot, later, within, after, pair, apart, skill, outside])
        s.commit()
        chapter_id, work_id = chapter.id, work.id
        in_chapter = {"story": {chapter.id}, "plot": {plot.id}, "character": {lead.id, friend.id}, "location": {inn.id},
                      "event": {within.id}, "character_relation": {pair.id}, "character_skill": {skill.id}, "idea": {idea.id}}
        only_other = {"story": {other.id}, "plot": {later.id}, "character": {named.id, stranger.id}, "location": {tower.id},
                      "event": {after.id}, "character_relation": {apart.id}, "character_skill": {outside.id}, "idea": set()}

    def ids_of(table: str, story_id: int) -> set[int]:
        response = client.get(f"/api/tables/{table}/records", params={"chapter": story_id, "limit": 500})
        assert response.status_code == 200, table
        return {item["id"] for item in response.json()["items"]}

    for table, expected in in_chapter.items():
        found = ids_of(table, chapter_id)
        # 出来事は作品に結ばず期間で拾うので、ほかのテストの行も入る
        assert expected <= found if table == "event" else found == expected, table
        assert not only_other[table] & found, table
        # 親の作品を選べば、章の分も全部入る
        assert expected | only_other[table] <= ids_of(table, work_id), table

    graph = client.get("/api/relations", params={"chapter": chapter_id}).json()
    assert {character["id"] for character in graph["characters"]} == in_chapter["character"]
    assert {relation["id"] for relation in graph["relations"]} == in_chapter["character_relation"]


@pytest.mark.parametrize("table", ["social_group", "social_group_member", "social_group_norm", "social_group_tie",
                                   "social_group_view", "episode", "character_motivation", "meme"])
def test_filter_by_chapter_every_table(client, world, table):
    response = client.get(f"/api/tables/{table}/records", params={"chapter": world.story_id})

    assert response.status_code == 200


def test_broken_constraints_tell_what_is_wrong_without_sql(client, world):
    pointed = client.post("/api/interface/location.delete_location.DeleteLocation", json={"args": {"location_id": world.location_id}})
    missing = client.patch(f"/api/tables/plot/records/{_plot_id(world)}", json={"location_id": 2**31 - 1})
    emptied = client.patch(f"/api/tables/idea/records/{world.idea_id}", json={"name": None})

    assert (pointed.status_code, emptied.status_code) == (409, 400), (pointed.text, emptied.text)
    assert "行がこの行を指している" in pointed.json()["detail"]
    assert emptied.json()["detail"] == "idea.name は空にできない"
    assert 400 <= missing.status_code < 500, missing.text
    for response in (pointed, missing, emptied):
        assert "SQL" not in response.text and "psycopg" not in response.text


def test_period_ends_after_it_starts(client, world):
    path = f"/api/tables/character/records/{world.character_ids[0]}"

    refused = client.patch(path, json={"end": "1169/12/31"})

    assert refused.status_code == 400 and "より前にできない" in refused.json()["detail"]
    # 前から逆さまの行も、期間に触らなければ直せる
    with get_env_session() as s, s.begin():
        s.get_one(Character, world.character_ids[0]).end = Stamp(1169, 12, 31)
    assert client.patch(path, json={"text": "直した"}).status_code == 200


def _plot_id(world) -> int:
    with get_env_session() as s:
        return s.get_one(Episode, world.episode_id).plot_id
