#!/usr/bin/env python3
"""データ編集 GUI の API。リポジトリのルートから次で起動する(`DEM_DATABASE_URL` などは他の python と同じ)。

    .venv/bin/python -m uvicorn gui.api.app:app --port 8765 --reload

口ごとに要るモジュールは、その口の関数の中で import する。Lambda のコールドスタートで、ほかの口のためのモジュールまで
読み込ませないため(web のセッションが呼ぶ入口・段は、表の口や地図のモジュールを要らない)。先頭に置くのは、
どの口でも要るものと、FastAPI が口を定義するときに要る返り値の型だけ。
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import os
import re
from collections.abc import Iterator
from typing import Any

from fastapi import Body, Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import OperationalError, StatementError
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import UnknownRecordError
from data_access_logic.episode.reading import EpisodeNeighbors
from data_access_logic.logs import configure_logging
from data_access_logic.map.story_route import StoryRoute
from data_access_logic.social_group.chapter_groups import ChapterGroups
from data_access_logic.social_group.group_timeline import GroupTimeline
from db import story_scope, writer
from db.guard import ProtectedRowError
from db.schema import engine, get_env_session
from gui.api import interface
from gui.api.models import (
    BatchItem, BatchRequest, BatchResponse, CharacterLocationsResponse, DetailMapResponse, Health,
    LocationCharactersResponse, MapsResponse, OptionList, OverviewResponse, RecordList, RecordResponse, RelationsResponse,
    RunRequest, RunResult, ScopeResponse, StoryCharactersResponse, TableCounts,
)

logger = logging.getLogger(__name__)
configure_logging()
# `/api/batch` の中の要求は合言葉の確かめのところで一つずつ出すので、httpx の行は重ねない
logging.getLogger("httpx").setLevel(logging.WARNING)

app = FastAPI(title="ai-novel-core GUI API", version="0.1.0")

# 公開の URL(Lambda の関数 URL など)に置くときの合言葉。呼ぶ側ごとに `名前=鍵` をカンマで区切って持つ(例: gui=…,web=…)。
# 呼ぶ側ごとに分けるのは、漏れる危険の高い web のセッションの鍵を、画面の鍵を止めずに替えたり外したりするため。
# 画面の Next.js のサーバー(`gui/web/app/api`)や web のセッションが付けて流す。空ならローカル向けとして確かめない
API_KEY_HEADER = "x-novel-api-key"


def _parse_api_keys(raw: str) -> dict[str, str]:
    keys: dict[str, str] = {}
    for entry in filter(None, (entry.strip() for entry in raw.split(","))):
        name, _, key = (part.strip() for part in entry.partition("="))
        if not name or not key:
            raise ValueError("NOVEL_API_KEYS は `名前=鍵` をカンマで区切って書く")
        keys[name] = key
    return keys


_API_KEYS = _parse_api_keys(os.environ.get("NOVEL_API_KEYS", ""))
# 合言葉なしで通すパス。Lambda Web Adapter の起動確認が叩く
_PUBLIC_PATHS = {"/api/ping"}


_RECORD_PATH = re.compile(r"\A/api/tables/(\w+)/records/(\d+)\Z")
# 問い合わせの引数で、作品を決める行を指すもの。上ほど確か
_STORY_QUERY = ("story_id", "episode_id", "location_id")


def _request_scope(path: str, query: dict[str, str], headers: Any) -> story_scope.Scope | None:
    """開いた行・問い合わせの引数の作品と暦か、画面が選んでいる作品(ヘッダ)と作品の暦。時刻はこの暦で出し入れする。"""
    from data_access_logic.story import scope

    fallback = story_scope.story_from_headers(headers)
    matched = _RECORD_PATH.match(path)
    args = {key: int(query[key]) for key in _STORY_QUERY if query.get(key, "").isdigit()}
    if matched is None and not args and fallback is None:
        return None
    with get_env_session() as s:
        story_id = custom_stamp_id = None
        if matched is not None:
            model = scope.model_of_table(matched.group(1))
            if model is not None:
                story_id = scope.story_of_row(s, model, int(matched.group(2)))
                custom_stamp_id = scope.custom_stamp_of_row(s, model, int(matched.group(2)))
        if story_id is None:
            story_id = scope.story_of_args(s, args)
        if custom_stamp_id is None:
            custom_stamp_id = scope.custom_stamp_of_args(s, args)
        return scope.scope_of(s, story_id if story_id is not None else fallback, custom_stamp_id)


# `_require_api_key` より先に書くので、合言葉を確かめたあとに回る
@app.middleware("http")
async def _story_scope(request: Request, call_next):
    from starlette.concurrency import run_in_threadpool

    found = await run_in_threadpool(_request_scope, request.url.path, dict(request.query_params), request.headers)
    if found is None:
        return await call_next(request)
    with story_scope.scoped(found):
        return await call_next(request)


@app.middleware("http")
async def _require_api_key(request: Request, call_next):
    if _API_KEYS and request.url.path not in _PUBLIC_PATHS:
        given = request.headers.get(API_KEY_HEADER, "").encode()
        caller = next((name for name, key in _API_KEYS.items() if hmac.compare_digest(given, key.encode())), None)
        if caller is None:
            return JSONResponse(status_code=401, content={"detail": f"{API_KEY_HEADER} が無いか違う"})
        # おかしな書き込みがあったときに、画面からか web のセッションからかを切り分けられるよう、鍵の名前だけを出す
        logger.info(f"{caller}: {request.method} {request.url.path}")
        request.state.caller = caller
    return await call_next(request)


# 画面の鍵の名前。画面からの書き込みは、ヘッダに関わらずいつも作者の手で書く
_GUI_CALLER = "gui"


def _writing_of(request: Request) -> writer.Writing:
    """書き込みの書き手(`db/writer.py`)。web のセッションは流れの書き手をヘッダで運ぶ。
    合言葉を確かめない手元の API は、書き手のヘッダが無ければ画面からの書き込みとみなす(手元の Claude は API を通さず入口を直に呼ぶ)。"""
    keyless_screen = not _API_KEYS and not writer.headers(writer.from_headers(request.headers))
    return writer.from_headers(
        request.headers, fixed_user=getattr(request.state, "caller", None) == _GUI_CALLER or keyless_screen)


def session_dep() -> Iterator[Session]:
    with get_env_session() as s:
        yield s


@app.exception_handler(UnknownRecordError)
async def _unknown_record(_request: Request, error: UnknownRecordError):
    return JSONResponse(status_code=404, content={"detail": str(error)})


@app.exception_handler(interface.ClaudeEntranceForbidden)
async def _claude_forbidden(_request: Request, error: interface.ClaudeEntranceForbidden):
    return JSONResponse(status_code=403, content={"detail": str(error)})


@app.exception_handler(ProtectedRowError)
async def _protected_row(_request: Request, error: ProtectedRowError):
    return JSONResponse(status_code=403, content={"detail": str(error)})


@app.exception_handler(ValueError)
async def _bad_value(_request: Request, error: ValueError):
    return JSONResponse(status_code=400, content={"detail": str(error)})


@app.exception_handler(StatementError)
async def _bad_bound_value(_request: Request, error: StatementError):
    # 列の型(Stamp)が bind で弾いた値。SQLAlchemy が ValueError を包んで投げる
    if isinstance(error.orig, ValueError):
        return JSONResponse(status_code=400, content={"detail": str(error.orig)})
    return JSONResponse(status_code=500, content={"detail": str(error)})


# ロック待ちの打ち切り・デッドロック・直列化の失敗。少し待って再試行してもらう
_DB_BUSY_SQLSTATES = {"55P03", "40P01", "40001"}


@app.exception_handler(OperationalError)
async def _db_busy(_request: Request, error: OperationalError):
    if getattr(error.orig, "sqlstate", None) in _DB_BUSY_SQLSTATES:
        return JSONResponse(status_code=503, content={"detail": "db is busy; retry later"})
    # 接続先などの db の内部を呼ぶ側へ出さない
    logger.error("db の操作に失敗した", exc_info=error)
    return JSONResponse(status_code=500, content={"detail": "db operation failed"})


@app.get("/api/ping")
def ping() -> dict[str, bool]:
    return {"ok": True}


@app.get("/api/health", response_model=Health)
def health() -> Health:
    return Health(dialect=engine.dialect.name)


@app.get("/api/warm_up", status_code=204)
def warm_up(s: Session = Depends(session_dep)) -> Response:
    """画面が見えている間、1 分ごとに叩く(`gui/web/components/ApiWarmUp.tsx`)。Lambda の実行環境は数分空くと落ち、
    冷えた要求は起動と db への接続(IAM 認証)で数秒待つので、実行環境とプールの接続を温めておく"""
    from sqlalchemy import select

    s.execute(select(1))
    return Response(status_code=204)


@app.get("/api/scope", response_model=ScopeResponse)
def get_scope(table: str | None = None, id: int | None = None) -> ScopeResponse:
    """時刻を数える作品と暦。`table` と `id` を渡せばその行の作品と暦、無ければ `story_id`・`episode_id`・`location_id` の
    引数か、画面が選んでいる作品(ヘッダ)と作品の暦(新しい行の既定)。画面は時刻の選択・タイムラインの計算をこの暦でする"""
    from data_access_logic.story import scope
    from gui.api.models import CalendarModel

    found = story_scope.current()
    if table is not None and id is not None:
        model = scope.model_of_table(table)
        if model is None:
            raise UnknownRecordError(f"表が無い: {table}")
        with get_env_session() as s:
            story_id = scope.story_of_row(s, model, id)
            found = scope.scope_of(s, story_id if story_id is not None else story_scope.current_story_id(),
                                   scope.custom_stamp_of_row(s, model, id))
    if found is None:
        return ScopeResponse()
    calendar = None if found.calendar is None else CalendarModel(**found.calendar.to_json())
    return ScopeResponse(story_id=found.story_id, custom_stamp_id=found.custom_stamp_id, calendar=calendar)


@app.get("/api/table_counts", response_model=TableCounts)
def table_counts(s: Session = Depends(session_dep)) -> TableCounts:
    """表ごとの行の数。トップページが出す(表の列などの情報は、画面が `gui/web/lib/tables.json` に持つ)"""
    from sqlalchemy import func, select

    from gui.api.tables import TABLES

    return TableCounts(counts={spec.name: s.scalar(select(func.count()).select_from(spec.model)) or 0 for spec in TABLES})


@app.get("/api/tables/{table}/records", response_model=RecordList)
def list_records(table: str, request: Request, q: str | None = None,
                 limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
                 sort: str | None = None, order: str | None = Query(None, pattern="^(asc|desc)$"),
                 s: Session = Depends(session_dep)) -> RecordList:
    from gui.api import records
    from gui.api.tables import spec_of

    spec = spec_of(table)
    reserved = {"q", "limit", "offset", "sort", "order"}
    filters = {key: value for key, value in request.query_params.items() if key not in reserved}
    return records.list_records(s, spec, q=q, limit=limit, offset=offset,
                                sort=sort or spec.sort, order=order or spec.order, filters=filters)


@app.get("/api/tables/{table}/options", response_model=OptionList)
def list_options(table: str, q: str | None = None, limit: int = Query(200, ge=1, le=2000),
                 ids: list[int] | None = Query(None),
                 s: Session = Depends(session_dep)) -> OptionList:
    from gui.api import records
    from gui.api.tables import spec_of

    return OptionList(items=records.options(s, spec_of(table), q=q, limit=limit, ids=ids))


@app.post("/api/tables/{table}/records", response_model=RecordResponse, status_code=201)
def create_record(table: str, data: dict[str, Any], http: Request,
                  s: Session = Depends(session_dep)) -> RecordResponse:
    from gui.api import records
    from gui.api.tables import spec_of

    from data_access_logic.story.scope import args_scope

    spec = spec_of(table)
    # 足す行の作品(`story_id`・`episode_id` などの欄)の暦で、欄の時刻を読む
    with args_scope(data, story_scope.story_from_headers(http.headers)):
        with writer.restored(_writing_of(http)), s.begin():
            record = records.create_record(s, spec, data)
        return records.response_of(s, spec, record)


@app.get("/api/tables/{table}/records/{record_id}", response_model=RecordResponse)
def get_record(table: str, record_id: int, s: Session = Depends(session_dep)) -> RecordResponse:
    from gui.api import records
    from gui.api.tables import spec_of

    return records.get_record(s, spec_of(table), record_id)


@app.patch("/api/tables/{table}/records/{record_id}", response_model=RecordResponse)
def update_record(table: str, record_id: int, data: dict[str, Any], http: Request,
                  s: Session = Depends(session_dep)) -> RecordResponse:
    from gui.api import records
    from gui.api.tables import spec_of

    spec = spec_of(table)
    with writer.restored(_writing_of(http)), s.begin():
        record = records.update_record(s, spec, record_id, data)
    return records.response_of(s, spec, record)


@app.post("/api/interface/{entrance_id}", response_model=RunResult)
def run_entrance(entrance_id: str, request: RunRequest, http: Request) -> RunResult:
    """db だけの入口を呼ぶ(入口の一覧は、画面が `gui/web/lib/entrances.json` に持つ)"""
    with writer.restored(_writing_of(http)):
        return RunResult(entrance=entrance_id,
                         result=interface.call(interface.db_entrance_class(entrance_id), request.args,
                                               story_scope.story_from_headers(http.headers)))


@app.post("/api/steps/{step_id}")
def run_step(step_id: str, http: Request, body: Any = Body(None)) -> Any:
    """db の段(`data_access_logic/<領域>/steps.py`)を一つのトランザクションで回す。web のセッション(`web_session/`)が、
    流れと AI を自分で持ったまま db に触る所だけを頼む"""
    from data_access_logic import step

    with writer.restored(_writing_of(http)):
        return step.run_json(step_id, body, story_scope.story_from_headers(http.headers),
                             story_given=story_scope.scope_in_headers(http.headers),
                             custom_stamp_id=story_scope.custom_stamp_from_headers(http.headers))


@app.post("/api/batch", response_model=BatchResponse)
async def batch(body: BatchRequest, request: Request) -> BatchResponse:
    """同じ時に出た GET をまとめて回す。Lambda は一つの実行環境で一つの要求しか受けないので、画面が並べて呼ぶと
    その数だけ実行環境が起き、それぞれがコールドスタートを待つ"""
    import httpx

    for path in body.paths:
        if not path.startswith("/api/") or path.startswith("/api/batch"):
            raise ValueError(f"まとめて回せないパス: {path}")
    # 一つずつの要求も合言葉の確かめとログを通るよう、受けた鍵をそのまま付ける
    key = request.headers.get(API_KEY_HEADER)
    story = request.headers.get(story_scope.STORY_HEADER)
    forwarded = {name: value for name, value in ((API_KEY_HEADER, key), (story_scope.STORY_HEADER, story)) if value}
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://batch", headers=forwarded or None) as client:
        responses = await asyncio.gather(*(client.get(path) for path in body.paths))
    return BatchResponse(responses=[
        BatchItem(status=response.status_code,
                  body=response.json() if response.headers.get("content-type") == "application/json"
                  else {"detail": response.text})
        for response in responses])


@app.get("/api/maps", response_model=MapsResponse)
def maps(s: Session = Depends(session_dep)) -> MapsResponse:
    """星ごとの地図の元データ。画面(`/maps`)が場所の座標・領域から描く"""
    from data_access_logic.map.category import CATEGORIES, CATEGORY_COLORS, SHAPE_OPACITY
    from data_access_logic.map.collect import planet_maps
    from data_access_logic.map.geometry import BEARINGS

    return MapsResponse(planets=planet_maps(s), categories=list(CATEGORIES),
                        category_colors=dict(CATEGORY_COLORS), shape_opacity=dict(SHAPE_OPACITY),
                        bearings=list(BEARINGS))


@app.get("/api/maps/detail", response_model=DetailMapResponse)
def detail_map(location_id: int, s: Session = Depends(session_dep)) -> DetailMapResponse:
    """場所の詳細マップの元データ。画面(`/maps/detail`)が、その場所の配下の詳細の場所を描く"""
    from data_access_logic.map.category import CATEGORIES, CATEGORY_COLORS, SHAPE_OPACITY
    from data_access_logic.map.detail import detail_map as collect_detail_map
    from data_access_logic.map.geometry import BEARINGS

    return DetailMapResponse(**dict(collect_detail_map(s, location_id)), categories=list(CATEGORIES),
                             category_colors=dict(CATEGORY_COLORS), shape_opacity=dict(SHAPE_OPACITY),
                             bearings=list(BEARINGS))


@app.get("/api/maps/{planet_id}.svg")
def map_svg(planet_id: int, s: Session = Depends(session_dep)) -> Response:
    from data_access_logic.map.collect import planet_maps
    from data_access_logic.map.render_svg import render_svg

    for planet_map in planet_maps(s):
        if planet_map.planet.id == planet_id:
            return Response(render_svg(planet_map.planet, planet_map.points, planet_map.shapes), media_type="image/svg+xml")
    raise UnknownRecordError(f"id={planet_id} の星に地図が無い(座標を持つ場所が無いか、星でない)")


@app.get("/api/story_route", response_model=StoryRoute)
def get_story_route(story_id: int, s: Session = Depends(session_dep)) -> StoryRoute:
    """作品の話を順に並べ、それぞれを地図に置く位置。地図(`/maps?story=`)が場所の移り変わりを描く"""
    from data_access_logic.map.story_route import story_route

    return story_route(s, story_id)


@app.get("/api/relations", response_model=RelationsResponse)
def relations(s: Session = Depends(session_dep)) -> RelationsResponse:
    """人物相関図の元データ。画面(`/relations`)が描く"""
    from data_access_logic.character.relation_graph import relation_graph
    from data_access_logic.map.render_svg import COLORS

    graph = relation_graph(s)
    return RelationsResponse(characters=graph.characters, relations=graph.relations, colors=list(COLORS))


@app.get("/api/chapter_groups", response_model=ChapterGroups)
def chapter_groups(story_id: int, s: Session = Depends(session_dep)) -> ChapterGroups:
    """章ごとの群れの木の元データ。章の人物が属する群れと、その上の群れを役割つきの成員と一緒に返す。画面(`/groups`)が描く"""
    from data_access_logic.social_group.chapter_groups import chapter_groups as build

    return build(s, story_id)


@app.get("/api/group_timeline", response_model=GroupTimeline)
def group_timeline(social_group_id: int, s: Session = Depends(session_dep)) -> GroupTimeline:
    """群れ一つの来歴・ルール・結んだプロットを時刻の順に返す。群れの木(`/groups`)で群れを押したときの横の欄が出す"""
    from data_access_logic.social_group.group_timeline import group_timeline as build

    return build(s, social_group_id)


@app.get("/api/character_locations", response_model=CharacterLocationsResponse)
def character_locations(time: str | None = None, s: Session = Depends(session_dep)) -> CharacterLocationsResponse:
    """人物ごとの居場所。人物一覧のツリー表示(`/tables/character?view=tree`)が場所ごとに束ねるのに使う。
    `time` を渡せば、その時刻にいる場所(その時刻にどこにもいない人物は出ない)"""
    from data_access_logic.character.latest_locations import latest_location_ids
    from db.stamp import Stamp

    return CharacterLocationsResponse(locations=latest_location_ids(s, Stamp.parse(time)))


@app.get("/api/location_characters", response_model=LocationCharactersResponse)
def location_characters(location_id: int, time: str, s: Session = Depends(session_dep)) -> LocationCharactersResponse:
    """`time` に `location_id` の場所か、その上位の場所にいる人物。話の登場人物の候補を、フォームの場所・時刻で絞るのに使う"""
    from data_access_logic.character.location_characters import location_character_ids
    from db.stamp import Stamp

    at = Stamp.parse(time)
    if at is None:
        raise ValueError("時刻が空")
    return LocationCharactersResponse(character_ids=location_character_ids(s, location_id, at))


@app.get("/api/story_characters", response_model=StoryCharactersResponse)
def story_characters(story_id: int, s: Session = Depends(session_dep)) -> StoryCharactersResponse:
    """`story_id` の作品(一番上の作品とその章・外伝)の話と、話の期間の出来事に出てくる人物。出てくる回数の多い順。
    話の登場人物の候補に使う"""
    from data_access_logic.story.story_characters import story_character_ids

    return StoryCharactersResponse(character_ids=story_character_ids(s, story_id))


@app.get("/api/overview", response_model=OverviewResponse)
def get_overview(story_id: int, since: str | None = None, until: str | None = None,
                 s: Session = Depends(session_dep)) -> OverviewResponse:
    """`since`〜`until`(章の暦。省けば章の期間)に掛かる話・プロット・出来事。画面(`/overview`)が話・プロット・出来事の列に並べる。画面は章の期間だけを読み、溜めた変更を書いたあとも同じ期間を読み直す"""
    from db.stamp import Stamp
    from gui.api import overview

    return overview.overview(s, story_id, Stamp.parse(since), Stamp.parse(until))


@app.get("/api/episode_neighbors", response_model=EpisodeNeighbors)
def episode_neighbors(episode_id: int, s: Session = Depends(session_dep)) -> EpisodeNeighbors:
    """同じ作品の時刻の順で前後の話。話の画面のタイトルの横の移動ボタンが使う"""
    from data_access_logic.episode.reading import neighbor_episodes

    return neighbor_episodes(s, episode_id)
