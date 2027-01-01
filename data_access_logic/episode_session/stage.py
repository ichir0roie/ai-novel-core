"""語り部(話を書くセッションの Claude)が人物役に取材するときに読む材料。

語り部の受け持ちはプロットと場所・時刻と人物の表層なので、話のプロット・時刻、場所、登場人物の外から見て分かること
(名前・年齢・性別・体格・装い・外見)と、登場人物のだれとだれが知り合いか(関係の名前だけ)を渡す。装いは、話の時刻に効いている装いのスキルの来歴の行(身に着けている物ごと)。
人物の芯・来歴(持ち物・記憶・隠し事の行も含む)、関係の説明・来歴、設定(アイデア)、前の話・本文は渡さない。人物の内側と、人物がこれまでに何をしたかは、
人物役が自分の知ることのできるデータ(`character/knowledge.py`)から動いて出す。
話の周りの出来事は、人物・場所を問わず渡す(話の外で人物たちが交わした会話(スキル `character-scenes`)を踏まえて
状況を起こすため)。範囲は同じ作品(章・外伝を含む)の前の話の時刻から次の話の時刻の手前までで、話の前・話のあいだ・話の後に分ける。
話のあいだと、話の前の新しい `constants.STAGE_EVENT_TEXT_COUNT` 件は本文で、それより前と話の後は要約で(要約がまだ無ければ本文で)渡す。
話の後の出来事は、先回りせず、食い違わないために読む。
話の期間に掛かる、登場人物の出るほかのプロットも渡す。人物のデータは話の始まりの時刻のものなので、話が長い期間にわたると、
そのあいだに人物に起きたこと(手に入れた物・見えるようになったもの)が後の場面の番から抜ける。
本文は取材のあと、書き手が本文の材料(`episode/brief.py`)を読んで書く。
"""
from __future__ import annotations

from typing import Any

from pydantic import model_serializer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from data_access_logic import constants
from data_access_logic.character.cast import age_at, relations_at
from data_access_logic.character.skills import outfit_at
from data_access_logic.character.models import CharacterMaterial, CharacterParameterValues, CharacterRelationLine
from data_access_logic.character.parameters import parameters_at
from data_access_logic.episode.material import load_episode
from data_access_logic.episode.mentions import cast_characters
from data_access_logic.episode.past import neighbor_starts
from data_access_logic.episode.ruby import name_readings
from data_access_logic.event.reading import EventRow
from data_access_logic.history_start import start_for_prompt
from data_access_logic.location.models import LocationLine, LocationMaterial
from data_access_logic.location.reading import location_at
from data_access_logic.material import (
    Material, NameReading, Timestamp, name_readings_for_prompt, reading_for_prompt,
)
from data_access_logic.plot.chain import ancestor_depths, descendant_ids
from data_access_logic.query import common_query
from data_access_logic.query.period import dated_alive_at, dated_ended_at
from data_access_logic.social_group import membership
from db.schema import Episode, Event, EventSummary, Location, Plot, PlotCharacter, SocialGroup
from data_access_logic.character.time_sense import TimeSense
from db.stamp import Stamp, period_end


class StageEpisode(Material):
    id: int
    start: Timestamp
    plot_text: str


class StageMember(Material):
    character: CharacterMaterial
    age: int | None = None
    # 話の時刻の値
    parameters: CharacterParameterValues
    # 話の時刻に効いている装いの行(身に着けている物ごと)
    outfit: list[str] = []
    # 話の時刻の所属(「群れの名: 役(序列)」)。語り部は全部を見る(人物役には知る相手で絞って渡る)
    groups: list[str] = []


class StagePlot(Material):
    id: int
    name: str
    start: Timestamp
    end: Timestamp | None = None
    text: str
    cast: list[str]
    # 本文のある話が付いていれば、その話の id
    episode_id: int | None = None


class Stage(Material):
    main_episode: StageEpisode
    # プロットに出る名前の読み
    name_readings: list[NameReading]
    # 話の場所とその親。広い順
    locations: list[LocationMaterial]
    # 来歴は話の時刻の年まで
    location: LocationLine | None = None
    cast: list[StageMember]
    # 両側とも登場人物で、話の時刻に続いている関係。初対面かどうかを語り部が見分ける
    relations: list[CharacterRelationLine]
    # 同じく、もう終わった関係(同じ向きに続いている関係の無い組だけ)。付き合いが終わっても、互いの顔と名前は知っている
    past_relations: list[CharacterRelationLine] = []
    # 話の周りの出来事(古い順)。話の時刻より前・話のあいだ(時刻〜終わり、終わりが空ならその日のうち)・それより後
    events_before: list[EventRow] = []
    events_during: list[EventRow] = []
    events_after: list[EventRow] = []
    # 出来事 id → 要約。要約で渡す出来事の分だけ
    event_summaries: dict[int, str] = {}
    # 話の期間に掛かる、登場人物の出るほかのプロット(古い順)
    plots_during: list[StagePlot] = []


class StageSerialized(Stage):
    # 語り部は人物 id で人物役を起こし、場面がいつかを番の知らせに書くので、id と時刻を残す
    @model_serializer
    def _for_narrator(self) -> dict[str, Any]:
        episode = self.main_episode
        return {
            # 時間帯は人物役が「いま」で受け取るのと同じ区切り(一日の長さが違う暦では、時の数と昼夜がずれる)
            "この話": {"話id": episode.id, "時刻": str(episode.start),
                     "時間帯": None if episode.start is None else TimeSense.current().part_of(episode.start),
                     **name_readings_for_prompt(self.name_readings),
                     "プロット": episode.plot_text},
            "場所(広い順)": [location.name for location in self.locations],
            "場所の説明": None if self.location is None else self.location.text,
            "場所の来歴(古い順)": [] if self.location is None else [
                f"{start_for_prompt(history.start)}: {history.description}" for history in self.location.histories],
            "登場人物": [{"人物id": member.character.id, "名前": member.character.name,
                      **reading_for_prompt(member.character.reading), "年齢": member.age,
                      "性別": member.parameters.sex, "体格": member.parameters.build,
                      "装い": member.outfit, "外見": member.parameters.appearance, "所属": member.groups}
                     for member in self.cast],
            "知り合い": [{"誰から": relation.character_1.name,
                      "誰へ": relation.character_2.name, "関係": relation.relation,
                      **({"誰からの呼び名": relation.called} if relation.called else {}),
                      **({"昔の関係": True} if past else {})}
                     for past, relations in ((False, self.relations), (True, self.past_relations)) for relation in relations],
            "話の前の出来事(古い順)": _events_for_narrator(self.events_before, self.event_summaries),
            "話のあいだの出来事(古い順)": _events_for_narrator(self.events_during, {}),
            "話の後の出来事(古い順。先回りしない)": _events_for_narrator(self.events_after, self.event_summaries),
            "話の期間に掛かるほかのプロット(古い順)": [
                {"プロットid": plot.id, "名前": plot.name, "時刻": str(plot.start),
                 "終わり": None if plot.end is None else str(plot.end), "人物": plot.cast, "筋": plot.text,
                 **({"話id": plot.episode_id} if plot.episode_id is not None else {})} for plot in self.plots_during],
        }


def _events_for_narrator(events: list[EventRow], summaries: dict[int, str]) -> list[dict[str, Any]]:
    return [{"出来事id": event.id, "名前": event.name, "時刻": str(event.time),
             "終わり": None if event.end is None else str(event.end), "場所": event.location_name,
             "居合わせた人物": [character.name for character in event.characters],
             **({"要約": summaries[event.id]} if event.id in summaries else {"本文": event.text})}
            for event in events]


def _summaries(s: Session, event_ids: list[int]) -> dict[int, str]:
    return dict(s.execute(select(EventSummary.event_id, EventSummary.text).where(EventSummary.event_id.in_(event_ids))).all())


def _last_moment(episode_start: Stamp, episode_end: Stamp | None) -> Stamp:
    """話のあいだの終わり。終わりが空なら、話の日のうち。"""
    if episode_end is not None:
        return episode_end
    return period_end(episode_start.digits[:3])


def _events_around(s: Session, episode: Episode) -> tuple[list[EventRow], list[EventRow], list[EventRow]]:
    start = episode.start
    assert start is not None
    last = _last_moment(start, episode.end)
    since, until = neighbor_starts(s, episode)
    upto = select(Event).options(*common_query.EVENT_LOAD_OPTIONS).where(Event.time <= last)
    if since is not None:
        upto = upto.where(Event.time >= since)
    later = select(Event).options(*common_query.EVENT_LOAD_OPTIONS).where(Event.time > last)
    if until is not None:
        later = later.where(Event.time < until)
    limit = constants.STAGE_EVENT_LIMIT
    upto_rows = list(reversed(s.scalars(
        upto.order_by(Event.time.desc(), Event.id.desc()).limit(limit * 2).execution_options(populate_existing=True)).all()))
    later_rows = s.scalars(
        later.order_by(Event.time.asc(), Event.id.asc()).limit(limit).execution_options(populate_existing=True)).all()
    before = [EventRow.model_validate(row) for row in upto_rows if row.time < start][-limit:]
    during = [EventRow.model_validate(row) for row in upto_rows if row.time >= start]
    return before, during, [EventRow.model_validate(row) for row in later_rows]


def _plots_during(s: Session, episode: Episode, cast_ids: set[int]) -> list[StagePlot]:
    """話の期間に掛かる、登場人物の出るほかのプロット。同じ世界の作品すべてから引く。親と子のプロットは、この話と同じ筋なので外す。"""
    start = episode.start
    assert start is not None
    plots = s.scalars(select(Plot).where(
        Plot.story_id.in_(common_query.world_story_ids(s, episode.story_id)),
        Plot.id.not_in(select(ancestor_depths([episode.plot_id]).c.id)), Plot.id.not_in(descendant_ids(episode.plot_id)),
        Plot.start < _last_moment(start, episode.end), or_(Plot.start >= start, Plot.end > start),
        Plot.id.in_(select(PlotCharacter.plot_id).where(
            PlotCharacter.character_id.in_(cast_ids), PlotCharacter.mentioned.is_(False))))
        .options(selectinload(Plot.plot_characters).joinedload(PlotCharacter.character), selectinload(Plot.episode))
        .order_by(Plot.start, Plot.id).execution_options(populate_existing=True)).all()
    return [StagePlot(id=plot.id, name=plot.name, start=plot.start, end=plot.end, text=plot.text,
                      cast=[link.character.name for link in plot.plot_characters if not link.mentioned],
                      episode_id=plot.episode.id if plot.episode is not None and plot.episode.main_text else None)
            for plot in plots]


def _groups_of(s: Session, character_id: int, time: Stamp) -> list[str]:
    memberships = membership.memberships_of(s, character_id, time)
    names = {group.id: group.name for group in s.scalars(select(SocialGroup).where(
        SocialGroup.id.in_([row.group_id for row in memberships]))).all()}
    return [f"{names[row.group_id]}: {'・'.join(role.role for role in row.roles) or '成員'}"
            + (f"(序列 {row.rank})" if row.rank is not None else "") for row in memberships]


def stage_of(s: Session, episode_id: int) -> StageSerialized:
    episode = load_episode(s, episode_id)
    time = episode.start
    if time is None:
        raise ValueError(f"話 id={episode_id} の時刻(start)が空")
    location_id = episode.location_id
    characters = cast_characters(episode)
    cast_ids = {character.id for character in characters}
    before, during, after = _events_around(s, episode)
    summarized = [event.id for event in before[:-constants.STAGE_EVENT_TEXT_COUNT or None]] + [event.id for event in after]

    def among_cast(lines: list[CharacterRelationLine]) -> list[CharacterRelationLine]:
        return [line for line in lines if line.character_1.id in cast_ids and line.character_2.id in cast_ids]
    relations = among_cast(relations_at(s, characters, time, dated_alive_at))
    directions = {(line.character_1.id, line.character_2.id) for line in relations}
    return StageSerialized(
        main_episode=episode,
        name_readings=name_readings(s, episode.story_id, episode.plot_text),
        locations=common_query.location_path(s, location_id) if location_id is not None else [],
        location=location_at(common_query.get_row(s, Location, location_id), time) if location_id is not None else None,
        cast=[StageMember(character=character, age=age_at(character, time), parameters=parameters_at(character, time),
                          outfit=outfit_at(s, character, time), groups=_groups_of(s, character.id, time))
              for character in characters],
        relations=relations,
        past_relations=[line for line in among_cast(relations_at(s, characters, time, dated_ended_at))
                        if (line.character_1.id, line.character_2.id) not in directions],
        events_before=before, events_during=during, events_after=after,
        event_summaries=_summaries(s, summarized) if summarized else {}, plots_during=_plots_during(s, episode, cast_ids),
    )
