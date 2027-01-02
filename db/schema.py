#!/usr/bin/env python3
from __future__ import annotations

from warnings import deprecated
import enum
from functools import cache
from typing import Any
import hashlib
import os
from datetime import datetime
from time import monotonic, sleep
from urllib.parse import quote

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, FetchedValue, Float, Integer, String, DECIMAL, JSON, TypeDecorator,
    cast,
    event,
    create_engine,
    ForeignKey,
    UniqueConstraint,
    select,
    Select,
    update,
    or_,
    and_,
    delete,
)
from sqlalchemy.orm import (
    Session,
    joinedload,
    selectinload,
    lazyload,
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
    validates,
    object_session,
)
from sqlalchemy.ext.hybrid import hybrid_property

from sqlalchemy import func
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.types import UserDefinedType
from sqlalchemy.engine import make_url

from db.polygon import parse_polygon
from db.postgres.timestamps import install_updated_at
from db.ruby import without_ruby
from db import local_env, story_scope
from db.stamp import Stamp, StampError, active_calendar, misread_western


class StampType(TypeDecorator):

    impl = BigInteger
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        parsed = Stamp.parse(value)
        if parsed is None:
            raise ValueError(f"Invalid stamp value: {value}")
        return parsed.to_int()

    def process_result_value(self, value, dialect):
        return Stamp.from_int(value)


class PolygonType(TypeDecorator):

    impl = JSON
    cache_ok = True

    def __init__(self):
        # 既定だと None が JSON の 'null' 文字列で入り、IS NULL で引けなくなる
        super().__init__(none_as_null=True)

    def load_dialect_impl(self, dialect):
        # PostgreSQL の json は等値の演算子を持たず、行ごとの DISTINCT・GROUP BY で落ちるので jsonb にする
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB(none_as_null=True))
        return dialect.type_descriptor(JSON(none_as_null=True))

    def process_bind_param(self, value, dialect):
        return parse_polygon(value)


class VectorType(UserDefinedType):
    """pgvector の `vector(次元)`。python では float の list で持ち、db とは `[0.1,0.2]` の文字列の形で受け渡す。"""

    # pgvector の python パッケージは numpy を引き込み、API(Lambda)のイメージを太らせるので使わない
    cache_ok = True

    def __init__(self, dimensions: int | None = None):
        self.dimensions = dimensions

    def get_col_spec(self, **kw):
        return "vector" if self.dimensions is None else f"vector({self.dimensions})"

    def bind_expression(self, bindvalue):
        # 文字列のまま渡すと text として比べられ、`<=>` が見つからない
        return cast(bindvalue, self)

    def bind_processor(self, dialect):
        def process(value):
            return None if value is None else "[" + ",".join(repr(float(x)) for x in value) + "]"
        return process

    def result_processor(self, dialect, coltype):
        def process(value):
            return None if value is None else [float(x) for x in value[1:-1].split(",")]
        return process

    class comparator_factory(UserDefinedType.Comparator):
        def cosine_distance(self, other):
            """コサイン距離(1 - コサイン類似度)。0 が同じ向き、2 が逆向き。"""
            return self.op("<=>", return_type=Float)(other)


# 表を読み取る側(alembic の autogenerate・db の写し)にも vector の列を型として読ませる
ischema_names["vector"] = VectorType


class Base(DeclarativeBase):

    # SQLite は型名が INTEGER の主キーだけを rowid として autoincrement するので、id は Integer にする。
    # sort_order は列の並び順。継承の段が一段深くなるごとに開始値を 100 増やし、同じクラス内では 10 刻みで振る(あとで列を挟みやすい)。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, sort_order=0)
    # 二つとも db が入れる(`db/postgres/timestamps.py`)ので、コードから書かない
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), comment="行を作った時刻", sort_order=90000)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), server_onupdate=FetchedValue(),
        comment="行を最後に直した時刻", sort_order=90010)


# 画面・入口の欄に出さない、db が入れる列
TIMESTAMP_COLUMNS = frozenset({"created_at", "updated_at"})


@event.listens_for(Base.metadata, "after_create")
def _install_updated_at(_metadata, connection, tables, **_kw) -> None:
    if connection.dialect.name == "postgresql":
        install_updated_at(connection, [table.name for table in tables])


class ContentBase(Base):
    """作品・人物・出来事・アイデア・話など、物語の中身を文章で持つテーブルの基底。"""

    __abstract__ = True

    # 長い文章の列(GUI では大きな入力欄。TODO の検索もこの列を見る)
    TEXT_COLUMNS: tuple[str, ...] = ("text",)
    # 子の行の配列として出し入れする relationship の名前(`db/child_lists.py`)
    CHILD_LISTS: tuple[str, ...] = ()


class TextBase(ContentBase):
    __abstract__ = True

    text: Mapped[str] = mapped_column(String,  nullable=False, sort_order=10000)


# 西暦の暦の行(`custom_stamp` の名)。月を持たない暦の行は西暦で数える
WESTERN_STAMP_NAME = "西暦"


def _calendar_column(sort_order: int) -> Any:
    """持ち主の行(プロット・出来事・人物・アイデア・場所・関係)の暦。子の行(来歴・知る相手・住まいなど)は持ち主の暦で数える。"""
    return mapped_column(Integer, ForeignKey("custom_stamp.id"), nullable=False, index=True,
                         comment="この行と子の行の時刻を数える暦", sort_order=sort_order)


def _reading_column(sort_order: int) -> Any:
    """名前の読み。人物役・語り部・本文の材料に名前と並べて渡し、本文のルビの元にもする(`data_access_logic/episode/ruby.py`)。"""
    return mapped_column(String, comment="名前(name)の読み。かなで書く。空なら決めていない", sort_order=sort_order)


class Location(TextBase):

    __tablename__ = "location"

    name: Mapped[str | None] = mapped_column(String, sort_order=200)
    reading: Mapped[str | None] = _reading_column(205)
    kind: Mapped[str | None] = mapped_column(String, sort_order=210)
    parent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("location.id"),
        comment="一つ上の場所。断面・知る相手・アイデアの効く場所は、この木をたどって配下の場所まで含む", sort_order=220)
    story_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("story.id"), index=True,
        comment="この場所の属する作品", sort_order=225)
    custom_stamp_id: Mapped[int] = _calendar_column(226)

    # 位置は経度・緯度・高度の一つの座標系だけで持つ。原点は星ごとに決めて、その星の text に書く
    location_world: Mapped[float | None] = mapped_column(DECIMAL, comment="世界線番号 W", sort_order=230)
    location_planet: Mapped[int | None] = mapped_column(Integer, comment="惑星番号 P", sort_order=240)
    location_longitude: Mapped[float | None] = mapped_column(DECIMAL, comment="経度。基準の子午線から東へ何度(西は負)", sort_order=250)
    location_latitude: Mapped[float | None] = mapped_column(DECIMAL, comment="緯度。赤道から北へ何度(南は負)", sort_order=260)
    location_altitude: Mapped[float | None] = mapped_column(DECIMAL, comment="高度。基準面から上へ何 m", sort_order=270)
    polygon: Mapped[dict | None] = mapped_column(
        PolygonType, comment="輪郭。GeoJSON の Polygon(`coordinates` は [経度, 緯度] の環の並び、"
        "先頭が外周で以降は穴)。地図では面として描く。経緯度が無くても持てる", sort_order=280)
    map_detail: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false",
        comment="詳細の場所か。町の中の場所・周りのエリア・人物の家など。全体の地図に出さず、"
        "詳細マップ(親の場所から開く)にだけ出す", sort_order=285)

    area: Mapped[float | None] = mapped_column(
        DECIMAL, comment="広さ。単位は決めていないが、親と子で揃える。"
        "子の広さは親未満、兄弟(同じ parent_id)を足しても親を超えない", sort_order=290)
    environment: Mapped[str | None] = mapped_column(String, comment="環境", sort_order=300)

    sample_region: Mapped[str | None] = mapped_column(
        String, comment="参考にした実在の地域(例: 「北欧」「地中海沿岸」)。"
        "固有名詞をそのまま使うのではなく、地理・気候・景観の手がかりとして持つ", sort_order=305)
    sample_culture: Mapped[str | None] = mapped_column(
        String, comment="参考にした実在の文化(例: 「遊牧」「稲作」)。"
        "風習・生活様式・価値観の手がかりとして持つ", sort_order=307)
    sample_era: Mapped[str | None] = mapped_column(
        String, comment="参考にした実在の時代(例: 「中世」「産業革命期」)。"
        "技術水準・社会制度の手がかりとして持つ", sort_order=308)

    start: Mapped[Stamp | None] = mapped_column(StampType, sort_order=310)
    end: Mapped[Stamp | None] = mapped_column(StampType, sort_order=320)

    # 書き込みは常に parent_id を直に触るので読み取り専用にする(外すと、同じ外部キーを二重に書こうとして SQLAlchemy が警告する)
    parent: Mapped["Location | None"] = relationship(
        remote_side="Location.id", viewonly=True, lazy="noload")
    children: Mapped[list[Location]] = relationship(viewonly=True)

    CHILD_LISTS = ("histories",)

    histories: Mapped[list["LocationHistory"]] = relationship(
        back_populates="location", lazy="selectin", cascade="all, delete-orphan",
        order_by="LocationHistory.start.desc().nulls_last()",
        doc="場所で起きたこと・変わったことを、出来事ごとに一行で持つ。話・出来事には、その時刻までに始まった行だけを渡す。"
        "時刻が空の行は構想で、話・出来事には渡さない")


class LocationHistory(Base):
    """場所の来歴を、起きた出来事ごとの一行で持つ子テーブル。場所の芯(時期を限らない姿)は `Location.text` に持つ。

    関係の来歴(CharacterRelationHistory)と同じく、ある時刻の話・出来事には、その時刻までに始まった行だけを渡す
    (`data_access_logic/location/reading.py` の `location_at`)ので、先の時刻の行を書き足しても、それより前には効かない。
    `start` が空の行は、起きる時期がまだ決まっていない構想で、時刻を渡さずに読むときだけ出す。
    行は、知る相手(`knowers`)に当たる人物だけが知る(人物の来歴・アイデアの履歴と同じ形)。足したときは知る相手が無く、
    話の前に AI が登場人物ごとに知っているかを決めて足す(`data_access_logic/knowledge/`)。
    """

    __tablename__ = "location_history"

    location_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("location.id"), index=True, nullable=False, sort_order=100)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="起きた時刻(この来歴が効き始める時刻)。空なら時期が決まっていない(話・出来事には渡さない)",
        sort_order=110)
    description: Mapped[str] = mapped_column(String, nullable=False, comment="来歴", sort_order=120)

    location: Mapped[Location] = relationship(back_populates="histories", lazy="noload")
    # 人物役(`data_access_logic/character/knowledge.py`)には、知る相手に当たる人物にだけ渡す
    knowers: Mapped[list["LocationHistoryKnower"]] = relationship(
        back_populates="history", lazy="selectin", cascade="all, delete-orphan", order_by="LocationHistoryKnower.id")

    def covers(self, time: Stamp) -> bool:
        return self.start is not None and self.start <= time


class Event(TextBase):

    __tablename__ = "event"

    name: Mapped[str] = mapped_column(String, sort_order=200)
    hidden: Mapped[bool] = mapped_column(
        Boolean, default=False,
        comment="場所の断面(ReadBrief)に出さないか。true なら full で読むときだけ出す。分類は持たず、name・text の書き方で表す",
        sort_order=210)
    importance: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5, server_default="5",
        comment="重視度(1〜10)。大きいほど出来事の年表で左の層に置く", sort_order=215)
    time: Mapped[Stamp] = mapped_column(
        StampType, index=True, comment="起きた時刻。期間のある出来事なら始まりで、終わりは end", sort_order=220)

    parent_event_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("event.id"), comment="上位の出来事(この出来事を含む大きな出来事)", sort_order=230)
    custom_stamp_id: Mapped[int] = _calendar_column(236)

    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("location.id"), index=True,
        comment="起きた場所。場所の断面(ReadBrief)は、その場所と配下で起きた出来事を読む", sort_order=240)
    location: Mapped[Location | None] = relationship(lazy="noload")
    expansion_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("expansion.id", ondelete="SET NULL"), index=True,
        comment="足した展開。展開の中で足すと `db/expansion_link.py` が入れるので、コードから書かない", sort_order=250)

    # 行動もここに入る(人物の行動に別表は無い)。誰の行動かは
    # event_character(中間テーブル、多対多)が持つ。空なら
    # 誰の行動でもない「ただ起きたこと」。
    event_characters: Mapped[list["EventCharacter"]] = relationship(
        back_populates="event", lazy="noload", cascade="all, delete-orphan", order_by="EventCharacter.id")

    end: Mapped[Stamp | None] = mapped_column(StampType, sort_order=260)

    parent_event: Mapped["Event | None"] = relationship(
        remote_side="Event.id", back_populates="child_events", lazy="noload"
    )
    child_events: Mapped[list["Event"]] = relationship(
        back_populates="parent_event", lazy="noload", cascade="all, delete-orphan"
    )
    summary: Mapped["EventSummary | None"] = relationship(lazy="noload", viewonly=True)


class EventCharacter(Base):
    __tablename__ = "event_character"

    event_id: Mapped[int] = mapped_column(Integer, ForeignKey("event.id"), index=True, sort_order=100)
    character_id: Mapped[int] = mapped_column(Integer, ForeignKey("character.id"), index=True, sort_order=110)

    event: Mapped["Event"] = relationship(back_populates="event_characters", lazy="noload")
    character: Mapped["Character"] = relationship(lazy="noload")


def summary_source_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class EventSummary(Base):
    __tablename__ = "event_summary"

    event_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("event.id"), unique=True, index=True, sort_order=100)
    source_hash: Mapped[str] = mapped_column(
        String, comment="要約した本文の sha256。本文と食い違ったら作り直す", sort_order=110)
    text: Mapped[str] = mapped_column(String, comment="要約", sort_order=120)


class EpisodeSummary(Base):
    """話の本文の要約。居合わせた人物役が、前の話を覚えている形で読む(`data_access_logic/character/knowledge.py`)。
    話のあとの差分の来歴は、本人が変わったこと(境遇・持ち物・知った秘密)だけにし、話の中でしたことの流れはこの要約で受け継ぐ。"""

    __tablename__ = "episode_summary"

    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id"), unique=True, index=True, sort_order=100)
    source_hash: Mapped[str] = mapped_column(
        String, comment="要約した本文の sha256。本文と食い違ったら作り直す", sort_order=110)
    text: Mapped[str] = mapped_column(String, comment="要約。場面ごとに、居合わせた人物と、起きたこと・交わした言葉", sort_order=120)


class EventSeed(Base):
    __tablename__ = "event_seed"

    text: Mapped[str] = mapped_column(String, comment="種", sort_order=100)
    consolidated: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False,
        comment="棚卸し(似た種をまとめる)を済ませたか。新しい種は false", sort_order=110)


class MemeCategory(enum.StrEnum):
    BELIEF = "信条"
    DESIRE = "欲求"
    SITUATION = "境遇"
    GROUP = "集団"
    LAW = "理"


MEME_CATEGORIES = tuple(category.value for category in MemeCategory)


class Meme(TextBase):
    """ミームは移り変わり・伝染していくものなので、どの元から抜き出したか、どの人物が持つかは持たない。
    ミームどうしで持つのは、反転した対(アンチミーム)だけ。
    """

    __tablename__ = "meme"

    category: Mapped[str | None] = mapped_column(
        String, nullable=True,
        comment=f"分類。{'/'.join(MEME_CATEGORIES)} のいずれか。空なら次の抽出で AI が振る",
        sort_order=200)
    anti_meme_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("meme.id", ondelete="SET NULL"), nullable=True, index=True,
        comment="反転したミーム(アンチミーム)。対の二行が互いを指す。空なら次の抽出で AI が作る",
        sort_order=210)


class Oracle(TextBase):
    """著者自身の創作・AI についての覚え書き。物語のデータではない。"""

    __tablename__ = "oracle"

    title: Mapped[str | None] = mapped_column(String, comment="題。覚え書きを呼ぶ名前", sort_order=200)


class StyleScope(enum.StrEnum):
    # 全体は AI が書くすべての文に効く。残りは使う所ごとの範囲で、使う所は 全体 → その範囲 の順に足す。
    # 人物役・語り部・出来事は 全体 → 作品の指示(story.instruction) → その範囲 の順に足す。
    # 本文は 全体 → 作品の指示 → 本文 → 推敲 → 話の指示(episode.instruction) の順に足す
    ALL = "全体"
    EPISODE = "本文"
    PLOT = "プロット"
    CHARACTER = "人物"
    HISTORY = "来歴"
    EVENT = "出来事"
    IDEA = "アイデア"
    MEME = "ミーム"
    RELATION = "関係"
    # 場所の説明と来歴。AI の生成には使わず、このセッションの Claude が書く前に読む
    LOCATION = "場所"
    # 作品・章の筋書き。AI の生成には使わず、このセッションの Claude が書く前に読む
    STORY = "筋書き"
    # 人物役・対話役のエージェントが取材メモ・返事(内心・行動・セリフ)を書く書き方
    ACTING = "人物役"
    # 語り部(話を書くセッションの Claude)が番の知らせを書き、場面を運ぶときの書き方と運び方
    NARRATOR = "語り部"
    # これまでの推敲で直したことと、その直し方をまとめた記録。本文の範囲の本文の行の後に足し、本文を書く・直すたびに見直す
    REVISION = "推敲"
    # 話・プロットに出てきたアイデアの呼び名・場所の来歴を、知った登場人物に AI が足すときの見立て(`data_access_logic/knowledge/`)。
    # 世界ごとの、何をどこまで知っているものとするかの好み
    KNOWLEDGE = "知識"
    # 本文を講評して見つけた、作者の書く力の課題の記録(スキル `critique-episode`)。
    # 作者が読み返すためのもので、AI に書かせる文にはどこにも足さない
    CRITIQUE = "講評"
    # 群れ(`social_group`)の芯・表の顔・ルール・来歴・所属の説明。AI の生成には使わず、このセッションの Claude が書く前に読む
    GROUP = "群れ"


STYLE_SCOPES = tuple(scope.value for scope in StyleScope)


class StylePreference(TextBase):
    """AI に書かせる文の文体の指示。範囲ごとに一行。
    使う所は、全体の行 → その範囲の行(本文は 全体 → 作品の指示 → 本文 → 推敲 → 話の指示)の順に、書くたびに db から読んで足す。
    仕事ごとの指示・材料の読み方のような、システムの挙動に関わる文はコードに持ち、ここには置かない。
    初期値はコードに持たない。行の無い範囲は何も足さない。"""

    __tablename__ = "style_preference"

    scope: Mapped[str] = mapped_column(
        String, nullable=False, unique=True,
        comment="効く範囲(`StyleScope`)。範囲ごとに一行。全体は AI が書くすべての文に、使う所の範囲(本文・プロットなど)は"
                "その所だけに効く",
        sort_order=200)


CHARACTER_KIND_PERSON = "人物"


class PersonalityLevel(enum.StrEnum):
    NONE = "無"
    LOW = "低"
    NORMAL = "並"
    HIGH = "高"
    MUST = "必"


PERSONALITY_LEVELS = tuple(level.value for level in PersonalityLevel)

# マスターテーブル `personality_level` の行の id(1始まり、上の宣言順)。
# マイグレーションはこの順で行を挿入するので、ここでの並びを変えたら移行も合わせて直す。
_PERSONALITY_LEVEL_IDS = {level.value: index + 1 for index, level in enumerate(PersonalityLevel)}
_PERSONALITY_LEVEL_LABELS = {id_: label for label, id_ in _PERSONALITY_LEVEL_IDS.items()}


class PersonalityLevelType(TypeDecorator):
    """性格の列。db には `personality_level`(無/低/並/高/必の5行だけのマスター)の id で持ち、
    Python 側は文字列(無/低/並/高/必)のまま扱えるようにする。
    """

    impl = Integer
    cache_ok = True

    @property
    def python_type(self) -> type:
        return str

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, int):
            return value
        if value in _PERSONALITY_LEVEL_IDS:
            return _PERSONALITY_LEVEL_IDS[value]
        raise ValueError(f"性格は {'/'.join(PERSONALITY_LEVELS)} のいずれか: {value!r}")

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return _PERSONALITY_LEVEL_LABELS.get(value, value)


class PersonalityLevelOption(Base):
    """`personality_level` マスター。性格の列(誠実性など)から FK で引かれる、無/低/並/高/必の5行だけ。"""

    __tablename__ = "personality_level"

    name: Mapped[str] = mapped_column(String, nullable=False, sort_order=10)


PERSONALITY_COLUMNS = (
    "sincerity", "curiosity", "proactivity", "cooperativeness", "sociability",
    "emotional_expression", "self_esteem", "self_efficacy", "stress_resilience",
    "flexibility_of_values", "sensitivity", "imagination",
    "self_control", "attachment_anxiety", "intimacy_avoidance",
)


PERSON_PARAMETER_COLUMNS = (
    "family_name", "sex", "height", "build", "first_person", "second_person", "third_person", "tone", "dialect",
)


class KnowerMixin:
    """来歴・履歴を知る人物と、知った時刻(`data_access_logic/character/knowledge.py`)。

    知る相手は人物だけ。アイデアの呼び名と場所の来歴は、話の前に AI が登場人物ごとに知っているかを決めて足す
    (`data_access_logic/knowledge/`)ので、まだ決めていない人物は行が無い。
    """

    knower_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="知る人物", sort_order=110)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="知った時刻。空ならいつ知ったか決まっておらず、人物役には渡さない", sort_order=130)


def _knower_args(subject: str) -> tuple:
    return (UniqueConstraint(subject, "knower_id"),)


class Character(ContentBase):
    """人物に限らず、国・組織・集団・物も一行として持つ(`kind` で区別)。

    ミームは人物どうしで移り変わり・伝染していくものなので、`Meme` 側との FK は持たない。
    人物の芯(説明・meme・行動原理・plot)は `text` に、出来事ごとの来歴は `CharacterHistory` に持つ。
    """

    __tablename__ = "character"

    # 長い文章の列。人物役(`data_access_logic/character/knowledge.py`)には、芯は知る相手に、
    # meme と行動原理は本人だけに渡り、plot はだれにも渡らない
    TEXT_COLUMNS = ("text", "meme", "principle", "plot")

    # 前の置き場。外見は `CharacterParameter.appearance` に書き、写し終わるまで `parameters_at` が無い人物の分だけ読む。写したら消す
    appearance: Mapped[str | None] = mapped_column(
        String, comment="外見。見て分かること(顔立ち・体つき・身なり・目に見える持ち物)", sort_order=9990)
    text: Mapped[str | None] = mapped_column(
        String, nullable=True, comment="人物の芯(経歴・立場・性格の説明)。いつの話・出来事にも渡す。本人と関係のある人物が知る", sort_order=10000)
    meme: Mapped[str | None] = mapped_column(
        String, comment="持つミーム。`- <古今表裏>: <文面>` の箇条書き", sort_order=10010)
    principle: Mapped[str | None] = mapped_column(
        String, comment="行動原理(ミームどうしの関係と、その人物を動かすもの)", sort_order=10020)
    plot: Mapped[str | None] = mapped_column(
        String, comment="その人物について進めたい筋書き", sort_order=10030)

    name: Mapped[str | None] = mapped_column(String, sort_order=210)
    reading: Mapped[str | None] = _reading_column(220)
    kind: Mapped[str] = mapped_column(
        String, default=CHARACTER_KIND_PERSON, nullable=False,
        comment="種別。「人物」か、人物以外の対象(国・組織・商会・氏族・集団・物など)", sort_order=230)
    story_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("story.id"), index=True,
        comment="この人物の属する作品", sort_order=235)
    custom_stamp_id: Mapped[int] = _calendar_column(236)

    main_character: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False,
        comment="メインキャラクターか。"
        "出来事・筋書きのランダム生成は、この列が false(サブキャラクター)の人物・対象だけを対象にする",
        sort_order=240)
    _start: Mapped[Stamp | None] = mapped_column(
        "start", StampType, comment="誕生。空なら分からない", sort_order=245)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="没年(この時からはいない)。空なら死んでいない", sort_order=250)

    # 出自は列を持たず、`locations` の一番古い行で表す
    CHILD_LISTS = ("parameters", "locations", "routines", "histories")

    # 列に写し終わるまで、列の空の人物は前の置き場(`parameters` の一番早く始まる行の start)から読む。写したら、ただの列に戻す
    @hybrid_property
    def start(self) -> Stamp | None:
        if self._start is not None:
            return self._start
        starts = [row.start for row in self.parameters if row.start is not None]
        return min(starts) if starts else None

    @start.inplace.setter
    def _start_setter(self, value: Stamp | str | int | None) -> None:
        self._start = Stamp.parse(value)

    @start.inplace.expression
    @classmethod
    def _start_expression(cls):
        first = (select(func.min(CharacterParameter.start)).where(CharacterParameter.character_id == cls.id)
                 .correlate(cls).scalar_subquery())
        return func.coalesce(cls._start, first)

    parameters: Mapped[list[CharacterParameter]] = relationship(
        back_populates="character", lazy="selectin", cascade="all, delete-orphan",
        order_by="CharacterParameter.id",
        doc="名字・外見・体格・口調・性格を、変わった時ごとに一行で持つ。行は start から先ずっと効き、後に始まる行が上書きする。"
        "初めの行は start を空にする")
    locations: Mapped[list[CharacterLocation]] = relationship(
        back_populates="character", lazy="selectin", cascade="all, delete-orphan",
        order_by="CharacterLocation.start.desc().nulls_last()",
        doc="住まい・拠点を期間ごとに一行で持つ。一番古い行が出自。出来事の当事者はこの居場所から選び、"
        "場所を知る相手にした来歴は、その時刻にそこ(配下も含む)に住む人物が知る"
    )
    routines: Mapped[list["CharacterRoutine"]] = relationship(
        back_populates="character", lazy="selectin", cascade="all, delete-orphan",
        order_by="[CharacterRoutine.start.desc().nulls_last(), CharacterRoutine.hour_from]",
        doc="人物モードで動かしていないときの、決まった居場所を一行ずつ持つ。行は期間(start〜end)のあいだ、毎日の一日の時間"
        "(hour_from〜hour_to)に効く。期間に入る行があって時間に当たらなければ住まいにいる"
    )
    histories: Mapped[list["CharacterHistory"]] = relationship(
        back_populates="character", lazy="selectin", cascade="all, delete-orphan",
        order_by="CharacterHistory.start.desc().nulls_last()",
        doc="来歴を、起きた出来事ごとに一行で持つ。装い・持ち物・記憶・隠し事は種別を付けた行にする。"
        "話・出来事には、その時刻までに始まり、まだ終わっていない行だけを渡す。時刻が空の行は構想で、話・出来事には渡さない。行は知る相手だけが知る"
    )
    events: Mapped[list[Event]] = relationship(
        secondary="event_character", viewonly=True, lazy="noload",
        order_by="[Event.time.desc(), Event.id.desc()]"
    )


class CharacterParameter(Base):
    """人物の名字・外見・体格・口調・性格を、変わった時ごとに一行で持つ。

    行は `start` から先ずっと効き、終わりを持たない(後に始まる行が上書きする)。空の列は「この行では決めない」。
    ある時刻の値は `data_access_logic/character/parameters.py` の `parameters_at` が、その時刻までに始まった行を
    始まりの古い順に重ねて決める。名字・外見・体格・口調は人物だけが持ち、人物以外の対象は空のまま。
    装い・持ち物は値の変わるたびに行が増えるので、ここでは持たず、来歴(CharacterHistory)に種別を付けた行で持つ。
    """

    __tablename__ = "character_parameter"

    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, sort_order=100)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="この値が効き始める時。空なら初めから", sort_order=110)

    family_name: Mapped[str | None] = mapped_column(
        String, comment="名字。結婚・養子・家の取り立てなどで変わる。名字を持たない身分なら空", sort_order=310)

    sex: Mapped[str | None] = mapped_column(String,  comment="性別", sort_order=320)
    height: Mapped[float | None] = mapped_column(DECIMAL, comment="背丈 cm", sort_order=330)
    build: Mapped[str | None] = mapped_column(String,  comment="体格", sort_order=340)
    appearance: Mapped[str | None] = mapped_column(
        String, comment="外見。見て分かること(顔立ち・髪・目・肌)。体つきは build に、身に着けている物は装いのスキルに書く",
        sort_order=345)

    first_person: Mapped[str | None] = mapped_column(String,  comment="一人称", sort_order=350)
    second_person: Mapped[str | None] = mapped_column(String,  comment="二人称", sort_order=360)
    third_person: Mapped[str | None] = mapped_column(String,  comment="三人称", sort_order=370)
    tone: Mapped[str | None] = mapped_column(
        String, comment="口調。話し方の表面だけ(語尾・言葉づかいの硬さ・人の呼び方・言い回しの癖)。何を言うか・場面でどう振る舞うかは"
        "書かない(性格・癖・思い込みから出る)。例は語尾・言い回しの断片だけにし、中身を持つ一文を書かない", sort_order=380)
    dialect: Mapped[str | None] = mapped_column(
        String, comment="方言。方言の種類か、標準語で話すならその癖(語尾・言い回し・訛り)", sort_order=385)

    # 性格。どの行でも決めていない軸は「並」(`data_access_logic/character/parameters.py`)
    sincerity: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="誠実性", sort_order=390)
    curiosity: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="好奇心", sort_order=400)
    proactivity: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="行動力", sort_order=410)
    cooperativeness: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="協調性", sort_order=420)
    sociability: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="社交性", sort_order=430)
    emotional_expression: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="感情表現", sort_order=440)
    self_esteem: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="自己肯定感", sort_order=450)
    self_efficacy: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="自己効力感", sort_order=460)
    stress_resilience: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="ストレス耐性", sort_order=470)
    flexibility_of_values: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="価値観の柔軟性", sort_order=480)
    sensitivity: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="感受性", sort_order=490)
    imagination: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"), comment="想像力", sort_order=500)
    # 誠実性(約束・事実を守るか)と分けて、衝動を抑えて決めた手順を続けられるか(ビッグファイブの勤勉性の芯)を持つ
    self_control: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"),
        comment="自制心。目先の欲・衝動を抑え、決めたことを続けられるか", sort_order=502)
    # 愛着の二つの軸。近しい相手との距離の取り方を、関係の行ごとでなく本人の傾きとして持つ
    attachment_anxiety: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"),
        comment="見捨てられ不安。近しい相手が離れていくことを恐れ、気持ちを確かめたがるか", sort_order=504)
    intimacy_avoidance: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"),
        comment="親密さの回避。人に頼らず、近づかれると距離を取るか", sort_order=506)
    # 性格ではなく立場の重さなので PERSONALITY_COLUMNS に入れない(人物役の「性格」に出さない)
    influence: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"),
        comment="影響力。町・組織での立場の重さ。人物モードで、一日の記録が世界を動かせる幅と、ほかの人物の一日から受ける影響の受けにくさ",
        sort_order=510)
    # 体の欲。性格でないので PERSONALITY_COLUMNS に入れない。どの行でも決めていなければ、年齢から決める(`expansion/needs.py`)
    appetite: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"),
        comment="食欲。人物モードで、空腹の増え方", sort_order=520)
    sleep_drive: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"),
        comment="睡眠欲。人物モードで、眠気の増え方と、眠りの長さ", sort_order=530)
    libido: Mapped[str | None] = mapped_column(
        PersonalityLevelType, ForeignKey("personality_level.id"),
        comment="性欲。人物モードで、人と触れ合いたい欲の増え方", sort_order=540)

    character: Mapped[Character] = relationship(back_populates="parameters", lazy="noload")

    def covers(self, time: Stamp) -> bool:
        return self.start is None or self.start <= time


class CharacterLocation(Base):

    __tablename__ = "character_location"

    character_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("character.id"), sort_order=100)
    location_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("location.id"), comment="住まい・拠点にする場所", sort_order=110)

    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="住み始めた時刻。空なら初めから", sort_order=120)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="離れた時刻(この時刻からはいない)。空ならまだいる", sort_order=130)

    character: Mapped[Character | None] = relationship(back_populates="locations", lazy="noload")
    location: Mapped[Location] = relationship(lazy="noload")


class CharacterRoutine(Base):
    """人物モード(`SimulateDay`)で動かしていない人物の、決まった居場所。動かしている人物がその場所・時間に来れば、そこにいる。

    行は start〜end の期間のあいだ、毎日 hour_from〜hour_to の時間に効く(時は人物の暦の一日の時の数。hour_to が hour_from 以下なら
    日付をまたぐ)。同じ時間に効く行が二つあれば、後に始まった行を使う。
    """

    __tablename__ = "character_routine"

    character_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, sort_order=100)
    location_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("location.id"), index=True, comment="決まった居場所(詳細の場所)", sort_order=110)
    hour_from: Mapped[int] = mapped_column(Integer, nullable=False, comment="毎日、ここにいる時間の始まりの時", sort_order=120)
    hour_to: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="毎日、ここにいる時間の終わりの時(この時からはいない)。始まり以下なら日付をまたぐ",
        sort_order=130)
    text: Mapped[str] = mapped_column(
        String, nullable=False, default="", server_default="", comment="ここでしていること(店を開けている・帳場に座っているなど)",
        sort_order=140)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="この決まりが始まった時刻。空なら初めから", sort_order=150)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="この決まりが終わった時刻(この時刻からは効かない)。空ならまだ続く", sort_order=160)

    character: Mapped[Character | None] = relationship(back_populates="routines", lazy="noload")
    location: Mapped[Location] = relationship(lazy="noload")


class CharacterRelation(TextBase):
    """`character_1_id` から見た `character_2_id` との関係を一行で持つ。

    `text` は時期を限らない関係の芯(どういう間柄か)。関係の中で起きたこと・変わったことは、人物の来歴と同じく
    起きた出来事ごとの行(CharacterRelationHistory)に積み、入口では `histories` の配列で出し入れする。
    行(芯・来歴)は `character_1` 本人と、知る相手(`knowers`)に当たる人物だけが知る。`character_2` も、知る相手に
    入っていなければ、`character_1` からどう見られているかを知らない。
    """

    __tablename__ = "character_relation"

    character_1_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True,
        comment="関係の主体となる人物", sort_order=100)
    character_2_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True,
        comment="関係の相手となる人物", sort_order=110)
    relation: Mapped[str] = mapped_column(
        String, nullable=False, comment="関係の短い名前(母・師・宿敵 など)", sort_order=120)
    called: Mapped[str | None] = mapped_column(
        String,
        comment="`character_1` が `character_2` を知っている呼び名(通り名・あだ名・表向きの名)。埋まっていれば、"
                "`character_1` の人物役には `character_2` の本当の名前・外見・芯・来歴を渡さず、この呼び名と関係の説明だけを渡す",
        sort_order=125)

    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="この関係が始まる時。空なら初めから", sort_order=130)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="この関係が終わる時。空なら続いている", sort_order=140)
    custom_stamp_id: Mapped[int] = _calendar_column(145)

    character_1: Mapped["Character"] = relationship(
        foreign_keys="CharacterRelation.character_1_id", lazy="noload")
    character_2: Mapped["Character"] = relationship(
        foreign_keys="CharacterRelation.character_2_id", lazy="noload")

    CHILD_LISTS = ("histories", "knowers")

    histories: Mapped[list["CharacterRelationHistory"]] = relationship(
        back_populates="relation_row", lazy="selectin", cascade="all, delete-orphan",
        order_by="CharacterRelationHistory.start.desc().nulls_last()",
        doc="関係の中で起きたこと・変わったことを、出来事ごとに一行で持つ。話・人物役には、その時刻までに始まった行だけを渡す。"
        "時刻が空の行は構想で、話・人物役には渡さない")
    knowers: Mapped[list["CharacterRelationKnower"]] = relationship(
        back_populates="relation_row", lazy="selectin", cascade="all, delete-orphan",
        order_by="CharacterRelationKnower.id",
        doc="この関係(芯と来歴)を知る人物と、知った時刻。character_1 本人は行が無くても知る。"
        "character_2 も、ここに入っていなければ character_1 からの見方を知らない")


class CharacterRelationHistory(Base):
    """関係の来歴を、起きた出来事ごとの一行で持つ子テーブル。関係の芯は `CharacterRelation.text` に持つ。

    人物の来歴(CharacterHistory)と同じく、ある時刻の話・人物役には、その時刻までに始まった行だけを渡す
    (`data_access_logic/character/cast.py` の `relations_at`)ので、先の時刻の行を書き足しても、それより前には効かない。
    `start` が空の行は、起きる時期がまだ決まっていない構想で、時刻を渡さずに読むときだけ出す。
    """

    __tablename__ = "character_relation_history"

    character_relation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character_relation.id"), index=True, nullable=False, sort_order=100)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="起きた時刻(この来歴が効き始める時刻)。空なら時期が決まっていない(話・人物役には渡さない)",
        sort_order=110)
    description: Mapped[str] = mapped_column(String, nullable=False, comment="来歴", sort_order=120)

    # `relation` は関係の名前の列と重なるので、親の行は `relation_row` と呼ぶ
    relation_row: Mapped[CharacterRelation] = relationship(back_populates="histories", lazy="noload")

    def covers(self, time: Stamp) -> bool:
        return self.start is not None and self.start <= time


class CharacterRelationKnower(KnowerMixin, Base):
    """関係の行(芯と来歴)を知る相手。`character_1` 本人のほかは、この行に当たる人物だけが関係を知る
    (`data_access_logic/character/cast.py` の `relations_at`)。"""

    __tablename__ = "character_relation_knower"
    __table_args__ = _knower_args("character_relation_id")

    character_relation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character_relation.id"), index=True, nullable=False, sort_order=100)

    relation_row: Mapped[CharacterRelation] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


class CharacterHistory(Base):
    """人物の来歴を、起きた出来事ごとの一行で持つ子テーブル。人物の芯は `Character.text` に持つ。

    時が進むにつれて起きたこと・変わった立場・境遇などを、起きた時刻を `start` にした行として書き足す。
    持ち物・記憶・隠し事のように出来事でないものも、種別(`kind`)を付けた行で持ち、失った・忘れた時刻を `end` にする。
    装いはここでなく、種別「装い」のスキル(CharacterSkill)で持つ。
    一つの行に時期の違う出来事をまとめない(同じ年でも、後の出来事が前の時刻の話に漏れ、知る相手も分けられなくなる)。
    ある時刻の話・出来事には、その時刻までに始まり、まだ終わっていない行だけを渡す(`data_access_logic/character/histories.py`)ので、
    先の時刻の行を書き足しても、それより前の話・出来事には効かない。
    `start` が空の行は、起きる時期がまだ決まっていない構想で、時刻を渡さずに読むときだけ出し、話・出来事には渡さない。
    行は、知る相手(`knowers`)に当たる人物だけが知る(本人も、知る相手に入っていなければ知らない。アイデアの履歴と同じ形)。
    """

    __tablename__ = "character_history"

    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, sort_order=100)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="起きた時刻(この来歴が効き始める時刻)。空なら時期が決まっていない(話・出来事には渡さない)",
        sort_order=110)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="効き終わる時刻(この時刻からは効かない)。空なら終わりを限らない", sort_order=115)
    kind: Mapped[str | None] = mapped_column(
        String, comment="種別(持ち物・記憶・隠し事など)。空なら起きた出来事", sort_order=120)
    description: Mapped[str] = mapped_column(String, nullable=False, comment="来歴", sort_order=130)

    character: Mapped[Character] = relationship(back_populates="histories", lazy="noload")
    # 人物役(`data_access_logic/character/knowledge.py`)には、知る相手に当たる人物にだけ渡す
    knowers: Mapped[list["CharacterHistoryKnower"]] = relationship(
        back_populates="history", lazy="selectin", cascade="all, delete-orphan", order_by="CharacterHistoryKnower.id")

    def covers(self, time: Stamp) -> bool:
        return self.start is not None and self.start <= time and (self.end is None or time < self.end)


class CharacterHistoryKnower(KnowerMixin, Base):
    """人物の来歴の行を知る相手。この行に当たる人物だけが来歴を知る。"""

    __tablename__ = "character_history_knower"
    __table_args__ = _knower_args("character_history_id")

    character_history_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character_history.id"), index=True, nullable=False, sort_order=100)

    history: Mapped[CharacterHistory] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


class CharacterSkill(TextBase):
    """人物の持つスキル(技・術・技能)と装い(身に着けている物)を一行で持つ。

    本文(`text`)はスキルの本質(何ができるか・仕組み・限界)で、アイデアの本文と同じく語り部と、話を書くセッションの Claude
    だけが読み、人物役にも AI の生成にも渡さない。身につけた・伸びた・衰えたなど、作中で起きたことは、人物の来歴と同じく
    起きた出来事ごとの行(CharacterSkillHistory)に積み、入口では `histories` の配列で出し入れする。人物が知るのはその行だけ。
    種別(`kind`)が「装い」の行は、身に着けている物一つ(外套・剣など)で、来歴の行は、着けた・傷んだ・手放したなどの移り変わり。
    装いは見た人にそのまま知れるので、その時刻に効いている来歴の行は、知る相手に関わらず見た目として渡す。
    """

    __tablename__ = "character_skill"

    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="スキルを持つ人物", sort_order=100)
    name: Mapped[str] = mapped_column(String, nullable=False, comment="スキルの名前", sort_order=200)
    kind: Mapped[str | None] = mapped_column(
        String, comment="種別。「装い」なら身に着けている物で、見た人に知れる。空なら技・術・技能", sort_order=210)
    text: Mapped[str] = mapped_column(
        String, nullable=False, comment="スキルの本質(何ができるか・仕組み・限界)。人物役には渡さない",
        sort_order=10000)

    character: Mapped[Character] = relationship(lazy="noload")

    CHILD_LISTS = ("histories",)

    histories: Mapped[list["CharacterSkillHistory"]] = relationship(
        back_populates="skill", lazy="selectin", cascade="all, delete-orphan",
        order_by="CharacterSkillHistory.start.desc().nulls_last()",
        doc="身につけた・伸びた・衰えたなどを、出来事ごとに一行で持つ。話・人物役には、その時刻までに始まり終わっていない行だけを渡し、"
        "そうした行の無いスキルは、持っていないものとして渡さない。時刻が空の行は構想で、話・人物役には渡さない。"
        "行は知る相手だけが知る")


class CharacterSkillHistory(Base):
    """スキルの来歴を、起きた出来事ごとの一行で持つ子テーブル。スキルの本質は `CharacterSkill.text` に持つ。

    人物の来歴(CharacterHistory)と同じく、ある時刻の話・人物役には、その時刻までに始まり、まだ終わっていない行だけを渡すので、
    先の時刻の行を書き足しても、それより前には効かない。`start` が空の行は、起きる時期がまだ決まっていない構想で、時刻を渡さずに読むときだけ出す。
    時とともに変わる(伸びた・衰えた・傷んだ)ときは、前の行を変わった時刻で終え(`end`)、変わった後の行を足す。
    行は、知る相手(`knowers`)に当たる人物だけが知る(本人も、知る相手に入っていなければ知らない)。
    """

    __tablename__ = "character_skill_history"

    character_skill_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character_skill.id"), index=True, nullable=False, sort_order=100)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="起きた時刻(この来歴が効き始める時刻)。空なら時期が決まっていない(話・人物役には渡さない)",
        sort_order=110)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="効き終わる時刻(この時刻からは効かない)。空なら終わりを限らない", sort_order=115)
    description: Mapped[str] = mapped_column(
        String, nullable=False, comment="来歴(身につけた・伸びた・衰えたなど、作中で起きたこと)", sort_order=120)

    skill: Mapped[CharacterSkill] = relationship(back_populates="histories", lazy="noload")
    # 人物役(`data_access_logic/character/knowledge.py`)には、知る相手に当たる人物にだけ渡す
    knowers: Mapped[list["CharacterSkillHistoryKnower"]] = relationship(
        back_populates="history", lazy="selectin", cascade="all, delete-orphan",
        order_by="CharacterSkillHistoryKnower.id")

    def covers(self, time: Stamp) -> bool:
        return self.start is not None and self.start <= time and (self.end is None or time < self.end)


class CharacterSkillHistoryKnower(KnowerMixin, Base):
    """スキルの来歴の行を知る相手。この行に当たる人物だけが来歴を知る。"""

    __tablename__ = "character_skill_history_knower"
    __table_args__ = _knower_args("character_skill_history_id")

    character_skill_history_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character_skill_history.id"), index=True, nullable=False, sort_order=100)

    history: Mapped[CharacterSkillHistory] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


class CharacterMotivation(TextBase):
    """人物がいま何をしたがっているか(モチベーション)を、一つの思いごとに一行で持つ。

    `start` から効き、`end` が空のあいだ効いている。果たした・消えたら `end` を付ける。強さが変わったら、前の行を変わった時刻で終え、
    同じ内容で新しい強さの行を足す(人物モードは足すことと `end` を付けることしかできないので、行を直さずに積む)。
    人物モード(`SimulateDay`)の人物の目がその時刻に効いている本人の行を読んで一時間ごとの手を決め、一日の記録が増減を足す。
    話の人物役も本人の行を読んで演じ、本文を反映するときに増減を書く。本人の内心なので、ほかの人物には渡さない。
    """

    __tablename__ = "character_motivation"
    __table_args__ = (
        CheckConstraint("strength BETWEEN 1 AND 5", name="ck_character_motivation_strength"),
        CheckConstraint("\"end\" IS NULL OR start < \"end\"", name="ck_character_motivation_span"),
    )

    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="思いを持つ人物", sort_order=100)
    start: Mapped[Stamp] = mapped_column(
        StampType, nullable=False, comment="思いが生まれた時刻(この時刻から効く)", sort_order=110)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="果たした・消えた・強さが変わった時刻(この時刻からは効かない)。空なら効いている", sort_order=115)
    strength: Mapped[int] = mapped_column(
        Integer, nullable=False,
        comment="強さ。1 気にかかる程度 / 2 機会があればしたい / 3 手間をかけてもしたい / 4 ほかを後回しにしてもしたい / "
        "5 何を捨てても果たしたい",
        sort_order=120)
    text: Mapped[str] = mapped_column(
        String, nullable=False, comment="何をしたいか・なぜか(本人の内心)", sort_order=10000)

    character: Mapped[Character] = relationship(lazy="noload")

    def covers(self, time: Stamp) -> bool:
        return self.start <= time and (self.end is None or time < self.end)


class NuanceKind(enum.StrEnum):
    HABIT = "癖"
    BELIEF = "思い込み"


class CharacterNuance(TextBase):
    """人物の、場面ごとの決まった振る舞い(癖)と、人や世の中を受け取るときの思い込みを、一つずつ一行で持つ。

    性格の段階(`CharacterParameter`)は大まかな傾きで、同じ段階でも人ごとに出方が違う。「止められると理由を返して押し通す」
    「礼は面と向かって言えず物を押しつける」のような、場面と振る舞いの組を細かく持つほうが、その人物の手を当てやすい。
    口調(`CharacterParameter.tone`)は話し方だけにし、振る舞いはここに分けて持つ(口調の行は後の行がまるごと上書きするので、
    振る舞いを口調に書くと、口調を直すたびに消える)。
    種別が「癖」の行は `situation`(場面)と `text`(振る舞い)の組、「思い込み」の行は `text` だけ(相手の言動をまずこう受け取る)。
    癖は相手(`target_character_id`)を持てる。同じ場面でも相手によって振る舞いが違う(幼なじみに待たされたら拗ねてみせるが、
    目上に待たされたら黙って待つ)ので、その相手との場面でだけ出る癖は相手を付けて持つ。
    `start` から効き、`end` が空のあいだ効く。変わったら前の行を変わった時刻で終え、変わった後の行を足す。
    本人の振る舞いの決まりなので、本人の人物役にだけ渡し、ほかの人物には渡さない(本人が自覚していなくても演じる側は知る)。
    """

    __tablename__ = "character_nuance"
    __table_args__ = (
        CheckConstraint("\"end\" IS NULL OR start IS NULL OR start < \"end\"", name="ck_character_nuance_span"),
        CheckConstraint("kind <> '癖' OR situation IS NOT NULL", name="ck_character_nuance_habit_situation"),
        CheckConstraint("kind = '癖' OR target_character_id IS NULL", name="ck_character_nuance_belief_target"),
    )

    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="振る舞いの主の人物", sort_order=100)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="効き始める時刻。空なら初めから", sort_order=110)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="効き終わる時刻(この時刻からは効かない)。空ならまだ続く", sort_order=115)
    kind: Mapped[str] = mapped_column(
        String, nullable=False, default=NuanceKind.HABIT.value, server_default=NuanceKind.HABIT.value,
        comment="種別。「癖」(場面と振る舞いの組)か「思い込み」(人や世の中をまずこう受け取る)", sort_order=120)
    situation: Mapped[str | None] = mapped_column(
        String, comment="癖の出る場面(止められたとき・褒められたとき・初対面の相手と など)。思い込みは空", sort_order=130)
    target_character_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("character.id"), index=True,
        comment="癖の出る相手。空なら相手を限らない。思い込みは空", sort_order=135)
    text: Mapped[str] = mapped_column(
        String, nullable=False, comment="癖なら、その場面でする振る舞い。思い込みなら、その中身", sort_order=10000)

    character: Mapped[Character] = relationship(foreign_keys="CharacterNuance.character_id", lazy="noload")
    target: Mapped[Character | None] = relationship(foreign_keys="CharacterNuance.target_character_id", lazy="noload")

    def covers(self, time: Stamp) -> bool:
        return (self.start is None or self.start <= time) and (self.end is None or time < self.end)


class Idea(TextBase):
    __tablename__ = "idea"

    name: Mapped[str] = mapped_column(String, sort_order=200)
    reading: Mapped[str | None] = _reading_column(205)
    kind: Mapped[str] = mapped_column(String, comment="種別(技術・制度・概念など)", sort_order=210)
    story_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("story.id"), index=True,
        comment="このアイデアの属する作品", sort_order=220)
    custom_stamp_id: Mapped[int] = _calendar_column(221)

    # 効く場所・時期は本体に持たず、履歴の行の場所・期間で持つ(`dictionary_query.idea_in_scope`)
    parent_idea_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("idea.id"), comment="上位のアイデア", sort_order=250)

    # 本文(`text`)は本質で、語り部と、話を書くセッションの Claude だけが読み、AI の生成には渡さない。作中の人物が知ることは、場所・時代ごとの作中での呼び名と
    # 受け止め方として、人物の来歴と同じく履歴(IdeaHistory)に積む。GUI では histories に並ぶ。
    CHILD_LISTS = ("histories",)

    histories: Mapped[list["IdeaHistory"]] = relationship(
        back_populates="idea", lazy="selectin", cascade="all, delete-orphan",
        order_by="IdeaHistory.start.desc().nulls_last()",
        doc="作中での呼び名と受け止め方を、場所・時代ごとに一行で持つ。作中の人物が知ることのできるのはこの行だけ(本文は人物には渡さない)。"
        "行は知る相手だけが知る")


class IdeaHistory(Base):
    """アイデアの履歴。作中での呼び名と受け止め方(作中の人物が知っていること)を、場所・時代ごとに一行で持つ。

    語り部と話を書くセッションの Claude には、話の時刻までに始まったアイデアをすべて渡し、作中の呼び名は話の時刻・場所に効く行から選ぶ。

    `location_id` の場所とその配下、`start` から `end` の手前までのあいだ効き、空の列はどこでも・いつでも効く。
    当てはまる行が無ければ本質の `name` をそのまま使う(`data_access_logic/idea/alias.py` の `called`)。
    行は、場所・期間に関わらず知る相手(`knowers`)に当たる人物だけが知る。場所・期間は、アイデアの効く範囲と作中の呼び名を決めるのにだけ使う。
    効く場所・時代にいる人物は、この名前でアイデアを認識している前提で本文を書く(`ai/instructions/materials.py` の `IDEA_NOTE`)。
    """

    __tablename__ = "idea_history"

    idea_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("idea.id"), index=True, nullable=False, sort_order=100)
    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("location.id"),
        comment="効く場所。この場所とその配下で効く。空ならどこでも効く", sort_order=110)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="効き始める時刻。空なら始まりを限らない", sort_order=120)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="効き終わる時刻(この時刻からは効かない)。空なら終わりを限らない", sort_order=130)
    name: Mapped[str] = mapped_column(String, nullable=False, comment="この場所・時代での作中の呼び名", sort_order=140)
    detail: Mapped[str | None] = mapped_column(
        String, comment="作中での受け止め方(作中の人物が、このアイデアについて知っていること)", sort_order=150)

    idea: Mapped[Idea] = relationship(back_populates="histories", lazy="noload")
    location: Mapped["Location | None"] = relationship(lazy="noload", viewonly=True)
    # 人物役(`data_access_logic/character/knowledge.py`)には、知る相手に当たる人物にだけ渡す。
    # アイデアの本文は人物役に渡さないので、人物が知ることのできるアイデアはこの行だけ
    knowers: Mapped[list["IdeaHistoryKnower"]] = relationship(
        back_populates="history", lazy="selectin", cascade="all, delete-orphan", order_by="IdeaHistoryKnower.id")


class IdeaHistoryKnower(KnowerMixin, Base):
    """アイデアの履歴(呼び名)の行を知る人物。この行に当たる人物だけが履歴を知る(効く場所・期間に住んでいても、当たらなければ知らない)。"""

    __tablename__ = "idea_history_knower"
    __table_args__ = _knower_args("idea_history_id")

    idea_history_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("idea_history.id"), index=True, nullable=False, sort_order=100)

    history: Mapped[IdeaHistory] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


# 埋め込みのベクトルの次元。埋め込みのモデル(`data_access_logic/embedding/`)はこの長さで返す。変えるときは表ごと作り直す
EMBEDDING_DIMENSIONS = 1024
EMBEDDING_SOURCE_CONSTRAINT = "uq_embedding_source"


class EmbeddingPart(enum.StrEnum):
    NAME = "名前"
    TEXT = "本文"
    CALLED = "呼び名"


class Embedding(Base):
    """行の文を、意味の近さで探すために埋め込んだベクトル。どの行のどの部分かは、出どころの外部キーの列のどれか一つと `part` で決まる。

    アイデアは名前と本文を一本ずつ、アイデアの来歴(呼び名)は行ごとに一本、プロットは本文を一本持つ。出どころの行を消せば一緒に消える。
    `source_hash` は埋め込んだ文の sha256。今の文と食い違うか行が無ければ古いとみなし、検索の前に作り直す
    (どこから行を直しても、書く側に作り直しを任せずに済む)。
    """

    __tablename__ = "embedding"
    __table_args__ = (
        CheckConstraint("num_nonnulls(idea_id, idea_history_id, plot_id) = 1", name="ck_embedding_one_source"),
        CheckConstraint("(idea_history_id IS NOT NULL) = (part = '呼び名')", name="ck_embedding_part"),
        # 名前は、作り直しの upsert(`embedding/steps.store_vectors`)が当たり先に使う
        UniqueConstraint("idea_id", "idea_history_id", "plot_id", "part", "model", name=EMBEDDING_SOURCE_CONSTRAINT,
                         postgresql_nulls_not_distinct=True),
    )

    idea_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("idea.id", ondelete="CASCADE"), index=True, comment="埋め込んだアイデア", sort_order=100)
    idea_history_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("idea_history.id", ondelete="CASCADE"), index=True,
        comment="埋め込んだアイデアの来歴(呼び名)の行", sort_order=110)
    plot_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("plot.id", ondelete="CASCADE"), index=True, comment="埋め込んだプロット", sort_order=120)
    part: Mapped[str] = mapped_column(String, nullable=False, comment="埋め込んだ部分(名前・本文・呼び名)", sort_order=200)
    model: Mapped[str] = mapped_column(String, nullable=False, comment="埋め込んだモデル", sort_order=210)
    source_hash: Mapped[str] = mapped_column(String, nullable=False, comment="埋め込んだ文の sha256", sort_order=220)
    embedding: Mapped[list[float]] = mapped_column(
        VectorType(EMBEDDING_DIMENSIONS), nullable=False, comment="ベクトル", sort_order=300)


class LocationHistoryKnower(KnowerMixin, Base):
    """場所の来歴の行を知る人物。この行に当たる人物だけが来歴を知る。"""

    __tablename__ = "location_history_knower"
    __table_args__ = _knower_args("location_history_id")

    location_history_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("location_history.id"), index=True, nullable=False, sort_order=100)

    history: Mapped[LocationHistory] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


def _knower_start(s: Session, row: KnowerMixin) -> Stamp | None:
    """知る人物の生まれ。"""
    character = getattr(row, "knower", None) or s.get(Character, row.knower_id)
    return None if character is None else character.start


@event.listens_for(Session, "before_flush")
def _date_new_knowers(s: Session, _flush_context, _instances) -> None:
    """知った時刻を渡さずに足した・直した知る相手に、知った時刻を入れる。
    知った時刻の空いた行は人物役に読ませない(`data_access_logic/character/knowledge.py`)ので、空のまま書かない。"""
    for row in [*s.new, *s.dirty]:
        if isinstance(row, KnowerMixin) and row.start is None:
            row.start = _knower_start(s, row)


def western_stamp_id(s: Session) -> int:
    """西暦の暦の行の id(同じ名の行があれば一番古い行)。"""
    with s.no_autoflush:
        found = s.scalar(select(func.min(CustomStamp.id)).where(CustomStamp.name == WESTERN_STAMP_NAME))
    if found is None:
        raise RuntimeError(f"暦の行「{WESTERN_STAMP_NAME}」が無い(`seed_master_rows` かマイグレーションで足す)")
    return found


@event.listens_for(Session, "before_flush")
def _place_new_rows_in_story(s: Session, _flush_context, _instances) -> None:
    """作品を渡さずに足した人物・アイデア・場所を文脈の作品に、暦を渡さずに足した持ち主の行と作品を文脈の暦
    (`db/story_scope.py`。文脈が無ければ西暦)に置く。"""
    scope = story_scope.current()
    for row in s.new:
        if isinstance(row, (Character, Idea, Location, SocialGroup)) and row.story_id is None and scope is not None:
            row.story_id = scope.story_id
        if isinstance(row, (*CALENDAR_OWNERS, Story)) and getattr(row, "custom_stamp_id") is None:
            setattr(row, "custom_stamp_id", scope.custom_stamp_id if scope is not None and scope.custom_stamp_id is not None
                    else western_stamp_id(s))


class CustomStamp(ContentBase):
    """暦。持ち主の行(プロット・出来事・人物・アイデア・場所・関係)が `custom_stamp_id` で持ち、その行と子の行の時刻を数える。
    時刻は西暦(`Stamp`)のまま db に入れ、表示と読み取りだけをこの暦で数える(`db/stamp.py` の `Calendar`)。
    月を持たない行は西暦(名は `WESTERN_STAMP_NAME`)。"""

    __tablename__ = "custom_stamp"

    TEXT_COLUMNS = ()
    name: Mapped[str] = mapped_column(String, nullable=False, comment="暦の名", sort_order=100)
    offset: Mapped[Stamp] = mapped_column(
        StampType, nullable=False,
        comment="この暦の 0 年 1 月 1 日 0 時に当たる西暦の時刻(西暦の行では使わない)", sort_order=110)
    hours_per_day: Mapped[int] = mapped_column(
        Integer, nullable=False, default=24, server_default="24", comment="一日の時間の数", sort_order=120)
    minutes_per_hour: Mapped[int] = mapped_column(
        Integer, nullable=False, default=60, server_default="60", comment="一時間の分の数", sort_order=122)
    seconds_per_minute: Mapped[int] = mapped_column(
        Integer, nullable=False, default=60, server_default="60",
        comment="一分の秒の数。秒は地球の秒のまま(一日の長さは 時間×分×秒)", sort_order=124)
    days_per_week: Mapped[int] = mapped_column(
        Integer, nullable=False, default=7, server_default="7", comment="一週の日数", sort_order=130)

    CHILD_LISTS = ("months",)

    months: Mapped[list["CustomStampMonth"]] = relationship(
        back_populates="custom_stamp", lazy="selectin", cascade="all, delete-orphan",
        order_by="CustomStampMonth.number", doc="一年の月を、月の順に一行ずつ持つ。日数の合計が一年の日数")


class CustomStampMonth(Base):
    __tablename__ = "custom_stamp_month"
    __table_args__ = (UniqueConstraint("custom_stamp_id", "number"),)

    custom_stamp_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("custom_stamp.id"), nullable=False, index=True, sort_order=100)
    number: Mapped[int] = mapped_column(Integer, nullable=False, comment="何月か(1 から)", sort_order=110)
    days: Mapped[int] = mapped_column(Integer, nullable=False, comment="この月の日数", sort_order=120)
    name: Mapped[str | None] = mapped_column(String, comment="月の呼び名。空なら数で呼ぶ", sort_order=130)
    outside_week_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0",
        comment="月の終わりの、週に数えない日の数(祭日など)。週は週に数える日だけで続く", sort_order=140)

    custom_stamp: Mapped[CustomStamp] = relationship(back_populates="months", lazy="noload")


class Story(TextBase):

    __tablename__ = "story"

    TEXT_COLUMNS = ("text", "instruction")

    name: Mapped[str] = mapped_column(String, sort_order=200)
    display_order: Mapped[int | None] = mapped_column(
        Integer, comment="作品一覧で同じ親の作品の中の並び。小さいほど上。空の作品は後ろに、一番早い話の順",
        sort_order=210)
    narou_novel_id: Mapped[int | None] = mapped_column(
        Integer, comment="小説家になろうの小説管理の画面の URL に出る小説の番号(Nコードではない)。"
                         "空の章・外伝の話は、番号のある一番近い親の作品の小説へ投稿する",
        sort_order=230)

    parent_story_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("story.id"), comment="親の作品。章・外伝は親の作品の子にする", sort_order=270)
    custom_stamp_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("custom_stamp.id"), nullable=False,
        comment="この作品で足す行(話・出来事・人物・アイデア・場所・関係)の暦の既定。行の時刻は行の暦で数える", sort_order=280)
    # 章の話を書くとき、親の作品の筋書きまでたどって渡す。書き込みは常に parent_story_id を直に触る
    parent_story: Mapped["Story | None"] = relationship(remote_side="Story.id", viewonly=True)

    instruction: Mapped[str] = mapped_column(
        String, nullable=False, default="", server_default="",
        comment="この作品と子孫(章・外伝)の作品で AI が書くすべての文に足す指示。空なら何も足さない", sort_order=10010)


class Plot(TextBase):
    """プロット。話の中身の筋も、話にしない世界の動き・章の流れも、この一つの形で持つ。親子で組む(`plot_link`。親はいくつでも持てる)。
    話はプロットから作り(`episode.plot_id`)、話とプロットは一対一。題・時刻・登場人物・場所はプロットが持ち、話はプロットから読む。"""

    __tablename__ = "plot"

    name: Mapped[str] = mapped_column(String, nullable=False, default="", server_default="", sort_order=200)
    story_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("story.id"), index=True, comment="属する作品(章)", sort_order=210)
    custom_stamp_id: Mapped[int] = _calendar_column(215)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, index=True, comment="時刻。話の付いたプロットでは話の時刻(話の題はプロットの名前)", sort_order=220)
    end: Mapped[Stamp | None] = mapped_column(StampType, sort_order=230)
    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("location.id"), index=True, comment="場所", sort_order=250)

    location: Mapped[Location | None] = relationship(lazy="noload")
    plot_characters: Mapped[list["PlotCharacter"]] = relationship(
        back_populates="plot", lazy="noload", cascade="all, delete-orphan", order_by="PlotCharacter.id")
    plot_social_groups: Mapped[list["PlotSocialGroup"]] = relationship(
        back_populates="plot", lazy="noload", cascade="all, delete-orphan", order_by="PlotSocialGroup.id")
    # 上位のプロット(このプロットを含む大きな流れ)への結び。一つの場面がいくつかの流れに属することもある
    parent_links: Mapped[list["PlotLink"]] = relationship(
        foreign_keys="PlotLink.child_plot_id", lazy="noload", viewonly=True, order_by="PlotLink.id")
    episode: Mapped["Episode | None"] = relationship(back_populates="plot", lazy="noload", viewonly=True, uselist=False)


class PlotLink(Base):
    """プロットの親子。子のプロットは、親のプロット(子を含む大きな流れ)をいくつでも持てる。輪は作らない。"""

    __tablename__ = "plot_link"
    __table_args__ = (UniqueConstraint("parent_plot_id", "child_plot_id"),)

    # どちらのプロットを消しても結びが残らないよう db で消す
    parent_plot_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plot.id", ondelete="CASCADE"), index=True, nullable=False, comment="親のプロット", sort_order=100)
    child_plot_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plot.id", ondelete="CASCADE"), index=True, nullable=False, comment="子のプロット", sort_order=110)


class Foreshadowing(TextBase):
    """伏線。張った話と回収する話を、話のプロットで指す(回収する話は、まだ本文の無いプロットでよい)。
    回収したかは持たず、指したプロットの話に本文があるかで決める(`foreshadowing/list_foreshadowings.py`)。"""

    __tablename__ = "foreshadowing"

    name: Mapped[str] = mapped_column(String, nullable=False, comment="伏線を呼ぶ名前", sort_order=200)
    story_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("story.id"), index=True, nullable=False, comment="作品", sort_order=210)
    planted_plot_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("plot.id", ondelete="SET NULL"), index=True, comment="伏線を張ったプロット", sort_order=220)
    payoff_plot_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("plot.id", ondelete="SET NULL"), index=True,
        comment="回収する(した)プロット。決めていなければ空", sort_order=230)
    text: Mapped[str] = mapped_column(
        String, nullable=False, comment="何をどう匂わせ、どう回収するか", sort_order=10000)


class PlotCharacter(Base):
    """プロットの登場人物と、名前だけ出る人物。"""

    __tablename__ = "plot_character"
    __table_args__ = (UniqueConstraint("plot_id", "character_id"),)

    plot_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plot.id", ondelete="CASCADE"), index=True, nullable=False, sort_order=100)
    character_id: Mapped[int] = mapped_column(Integer, ForeignKey("character.id"), index=True, nullable=False, sort_order=110)
    mentioned: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False,
        comment="登場せず、プロット・本文に名前が出るだけの人物か", sort_order=120)

    plot: Mapped["Plot"] = relationship(back_populates="plot_characters", lazy="noload")
    character: Mapped["Character"] = relationship(lazy="noload")


class PlotSocialGroup(Base):
    """プロットと、その筋で動く群れの結び。群れの時期ごとの動き(段取り)を、群れの画面とオーバービューから引くのに使う。
    結んでも、成員の人物役・人物モードには渡らない(成員が知って動く狙いは群れの来歴に書く)。"""

    __tablename__ = "plot_social_group"
    __table_args__ = (UniqueConstraint("plot_id", "social_group_id"),)

    # どちらを消しても結びが残らないよう db で消す
    plot_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plot.id", ondelete="CASCADE"), index=True, nullable=False, sort_order=100)
    social_group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id", ondelete="CASCADE"), index=True, nullable=False, sort_order=110)

    plot: Mapped["Plot"] = relationship(back_populates="plot_social_groups", lazy="noload")


class PlotTextHistory(Base):
    """プロットの文を直す前の文。文が変わるたびに、どの書き方(GUI・入口・API の段)でも一行足す(`db/text_history.py`)。
    今の文は `plot.text` にあり、ここには置き換えられた古い文だけが並ぶ。直した時刻は `created_at`。"""

    __tablename__ = "plot_text_history"

    # プロットを消せば履歴も残さない
    plot_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plot.id", ondelete="CASCADE"), index=True, nullable=False, comment="プロット", sort_order=100)
    text: Mapped[str] = mapped_column(String, nullable=False, comment="直す前のプロットの文", sort_order=110)


class Episode(ContentBase):
    """話。本文を持つ。題・時刻・作品・暦・登場人物・場所は、話のプロット(`plot_id`)が持つ。話とプロットは一対一。
    話の口はプロットを書かない。プロットの列はプロットの口(`CommitPlot`)だけで書く。"""

    __tablename__ = "episode"

    TEXT_COLUMNS = ("main_text", "instruction")

    main_text: Mapped[str] = mapped_column(
        String, nullable=False, default="", server_default="",
        comment="本文。まだ書いていない話(枠だけ)は空文字", sort_order=10000)

    # 作品は話のプロットの作品。章の話は章の作品に付け、書くときは親の作品の筋書きまでたどる
    story: Mapped[Story] = relationship(
        secondary="plot", primaryjoin="Episode.plot_id == Plot.id", secondaryjoin="Plot.story_id == Story.id",
        lazy="noload", viewonly=True)
    # 話はいつもプロットから作るので、プロットの無い話は無い。話が付いている間はプロットを消せない
    plot_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("plot.id"), unique=True, nullable=False,
        comment="この話のプロット。話とプロットは一対一。題・時刻・登場人物・場所もプロットが持つ", sort_order=285)
    # 話を読むところはどこもプロットの文・場所を使うので、いつも一緒に読む
    plot: Mapped["Plot"] = relationship(back_populates="episode", lazy="selectin")
    summary: Mapped["EpisodeSummary | None"] = relationship(lazy="noload", viewonly=True)

    letters: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="字数。本文から数える(ルビは数えない)", sort_order=290)

    instruction: Mapped[str] = mapped_column(
        String, nullable=False, default="", server_default="",
        comment="この話の本文・プロットを書くときに足す指示。空なら何も足さない", sort_order=10020)

    @validates("main_text")
    def _letters_follow_text(self, _key, value):
        self.letters = len(without_ruby(value or ""))
        return value

    @property
    def plain_text(self) -> str:
        """ルビを外した本文。語を拾う・要約するなど、本文を直さない所が読む。"""
        return without_ruby(self.main_text or "")

    def _plot_row(self) -> "Plot":
        # 足したばかりで plot_id だけを入れた行も、プロットを読んで返す
        if self.plot is None:
            s = object_session(self)
            assert s is not None and self.plot_id is not None, "話のプロットが無い"
            self.plot = s.get_one(Plot, self.plot_id)
        return self.plot

    # 題・時刻・作品・暦は話のプロットが持つ(題はプロットの名前)。話の列には持たず、プロットの列を読むだけ(書くのはプロットの口)。
    # 問い合わせの中では、話のプロットの列を引く副問い合わせになる(作品の中の話は時刻の順に並び、空の話は後ろに id 順)
    @hybrid_property
    def story_id(self) -> int:
        return self._plot_row().story_id


    @story_id.inplace.expression
    @classmethod
    def _story_id_expression(cls):
        return select(Plot.story_id).where(Plot.id == cls.plot_id).correlate_except(Plot).scalar_subquery()

    # この話と子の行の時刻を数える暦
    @hybrid_property
    def custom_stamp_id(self) -> int:
        return self._plot_row().custom_stamp_id


    @custom_stamp_id.inplace.expression
    @classmethod
    def _custom_stamp_id_expression(cls):
        return select(Plot.custom_stamp_id).where(Plot.id == cls.plot_id).correlate_except(Plot).scalar_subquery()

    @hybrid_property
    def title(self) -> str:
        return self._plot_row().name


    @title.inplace.expression
    @classmethod
    def _title_expression(cls):
        return select(Plot.name).where(Plot.id == cls.plot_id).correlate_except(Plot).scalar_subquery()

    @hybrid_property
    def start(self) -> Stamp | None:
        return self._plot_row().start


    @start.inplace.expression
    @classmethod
    def _start_expression(cls):
        return select(Plot.start).where(Plot.id == cls.plot_id).correlate_except(Plot).scalar_subquery()

    @hybrid_property
    def end(self) -> Stamp | None:
        return self._plot_row().end


    @end.inplace.expression
    @classmethod
    def _end_expression(cls):
        return select(Plot.end).where(Plot.id == cls.plot_id).correlate_except(Plot).scalar_subquery()

    @property
    def plot_text(self) -> str:
        return self.plot.text

    @property
    def location_id(self) -> int | None:
        return self.plot.location_id

    @property
    def plot_characters(self) -> list["PlotCharacter"]:
        """プロットの登場人物と名前だけ出る人物(`Plot.plot_characters` を読んだときだけ入る)。"""
        return self.plot.plot_characters

    @property
    def location(self) -> Location | None:
        """プロットの場所(`Plot.location` を読んだときだけ入る)。"""
        return self.plot.location


class EpisodeTextHistory(Base):
    """話の本文を直す前の本文。本文が変わるたびに、どの書き方(GUI・入口・API の段)でも一行足す(`db/text_history.py`)。
    今の本文は `episode.main_text` にあり、ここには置き換えられた古い本文だけが並ぶ。直した時刻は `created_at`。"""

    __tablename__ = "episode_text_history"

    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id"), index=True, nullable=False, comment="話", sort_order=100)
    main_text: Mapped[str] = mapped_column(String, nullable=False, comment="直す前の本文", sort_order=110)


class EpisodeEventUse(enum.StrEnum):
    PREMISE = "前提"
    ADOPTED = "取り込み"
    CONFLICT = "食い違い"


class EpisodeEvent(Base):
    """話がどの出来事を使ったか。本文を書くときに指した出来事を結ぶ。"""

    __tablename__ = "episode_event"
    __table_args__ = (UniqueConstraint("episode_id", "event_id"),)

    # どの消し方でも結びが残らないよう db で消す
    episode_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("episode.id", ondelete="CASCADE"), index=True, nullable=False, sort_order=100)
    event_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("event.id", ondelete="CASCADE"), index=True, nullable=False, sort_order=110)
    use: Mapped[str] = mapped_column(
        String, nullable=False, default=EpisodeEventUse.PREMISE.value, server_default=EpisodeEventUse.PREMISE.value,
        comment="使い方(`EpisodeEventUse`)。前提は話より前に起きて登場人物に効く出来事、取り込みは場面として描いた出来事、"
                "食い違いは話と両立せず、まだ片付いていない出来事",
        sort_order=120)

    episode: Mapped["Episode"] = relationship(lazy="noload", viewonly=True)
    event: Mapped["Event"] = relationship(lazy="noload", viewonly=True)


def _level_column(comment: str, sort_order: int) -> Any:
    """無・低・並・高・必 の段の列。空なら並と読む。"""
    return mapped_column(PersonalityLevelType, ForeignKey("personality_level.id"), comment=comment, sort_order=sort_order)


def _span_check(table: str) -> CheckConstraint:
    return CheckConstraint("\"end\" IS NULL OR start IS NULL OR start < \"end\"", name=f"ck_{table}_span")


class SocialGroup(ContentBase):
    """群れ。国・都市・村・家・親族・冒険者・冒険者チーム・商会・組・教団などを、種別(`kind`)のタグだけで分けて一種類で持つ。

    扱いを変えるのは領分(`territory_location_id`)だけ。領分を持つ群れには、その場所(配下も含む)に住んでいる人物が、
    住んでいるあいだ住人として入る。群れの上下は `SocialGroupParent` の期間つきの行(多対多)で持ち、下の群れの成員は
    上の群れの成員とみなす(領分を持つ上の群れへは、その領分に住んでいるあいだだけ)。人の所属は `SocialGroupMember`、
    ルールは `SocialGroupNorm` に持つ。だれが何を知るかは知る相手の行だけで決まる(`data_access_logic/social_group/`)。
    """

    __tablename__ = "social_group"
    __table_args__ = (_span_check("social_group"),)

    TEXT_COLUMNS = ("text", "public_text", "plot")

    story_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("story.id"), index=True, comment="群れのある作品(一番上の作品)", sort_order=110)
    custom_stamp_id: Mapped[int] = _calendar_column(115)
    name: Mapped[str] = mapped_column(String, nullable=False, comment="群れの本当の名(成員が使う名)", sort_order=120)
    reading: Mapped[str | None] = _reading_column(125)
    kind: Mapped[str] = mapped_column(
        String, nullable=False,
        comment="種別のタグ(国・都市・町・村・家・親族・冒険者・冒険者チーム・商会・組・教団など)。一覧の絞りと生成の手がかりにだけ使い、"
                "扱いは分けない", sort_order=130)
    public_name: Mapped[str | None] = mapped_column(
        String, comment="外の者が知る通り名。空なら外にも name で知られる", sort_order=140)
    territory_location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("location.id"), index=True,
        comment="領分(国・街・村の場所)。この場所と配下に住む人物を、住んでいるあいだ住人(成員)とみなす。"
                "下の群れからのみなし所属も、領分に住んでいるあいだだけ。同じ場所を領分にする群れは、期間を重ねて置けない",
        sort_order=150)
    known_location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("location.id"), index=True,
        comment="この場所と配下に住む人物は、表の顔(public_name・public_text)を住み始めた時刻から知る", sort_order=160)
    base_location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("location.id"), comment="拠点(ギルドの建物・家・組の本部)", sort_order=170)
    influence: Mapped[str | None] = _level_column("世間での群れの重さ", 180)
    hierarchy: Mapped[str | None] = _level_column("序列の厳しさ。高いほど上の者の言葉に逆らえない。空なら並", 190)
    closedness: Mapped[str | None] = _level_column("よそ者への閉じ方。高いほど外の者に口をつぐむ。空なら並", 200)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="群れが起こった時刻。空なら物語より前から", sort_order=210)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="群れがなくなった時刻(この時刻からはない)。空ならまだある", sort_order=220)
    text: Mapped[str] = mapped_column(
        String, nullable=False, default="", comment="群れの芯(何をする群れか、内側の形)。成員の人物役に渡す", sort_order=10000)
    public_text: Mapped[str | None] = mapped_column(
        String, comment="外から見た群れの姿(世間の噂・表の看板)。中の事情は書かない", sort_order=10010)
    plot: Mapped[str | None] = mapped_column(String, comment="群れの筋書き。人物役には渡さない", sort_order=10020)

    CHILD_LISTS = ("parents", "histories")

    parents: Mapped[list["SocialGroupParent"]] = relationship(
        foreign_keys="SocialGroupParent.social_group_id", back_populates="group", lazy="selectin",
        cascade="all, delete-orphan", order_by="SocialGroupParent.start.desc().nulls_last()",
        doc="この群れが属する上の群れを、期間ごとに一行で持つ。同じ時刻に親をいくつ持ってもよい。離反は行を end で閉じ、新しい行を足す")
    histories: Mapped[list["SocialGroupHistory"]] = relationship(
        back_populates="group", lazy="selectin", cascade="all, delete-orphan",
        order_by="SocialGroupHistory.start.desc().nulls_last()",
        doc="代替わり・決定・抗争・離反を、起きた出来事ごとに一行で持つ。行は知る相手だけが知る。時刻が空の行は構想で、話・出来事には渡さない")


class SocialGroupParent(Base):
    """群れの上下(多対多・期間つき)。下の群れの成員は、この行の期間、上の群れの成員とみなす。輪は作らない(入口で止める)。"""

    __tablename__ = "social_group_parent"
    __table_args__ = (_span_check("social_group_parent"),)

    social_group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id"), index=True, nullable=False, comment="属する(下の)群れ", sort_order=100)
    parent_social_group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id"), index=True, nullable=False, comment="属される(上の)群れ", sort_order=110)
    member_role: Mapped[str | None] = mapped_column(
        String, comment="下の群れの成員が、上の群れで持つ役(冒険者・分家の者・領民・下部の組員)。空なら役なし", sort_order=120)
    text: Mapped[str | None] = mapped_column(String, comment="つながりの中身", sort_order=130)
    start: Mapped[Stamp | None] = mapped_column(StampType, comment="属し始めた時刻", sort_order=140)
    end: Mapped[Stamp | None] = mapped_column(
        StampType, comment="離れた時刻(この時刻からは属さない)。空ならまだ属している", sort_order=150)

    group: Mapped[SocialGroup] = relationship(
        foreign_keys="SocialGroupParent.social_group_id", back_populates="parents", lazy="noload")
    parent: Mapped[SocialGroup] = relationship(foreign_keys="SocialGroupParent.parent_social_group_id", lazy="noload")


class SocialGroupHistory(Base):
    """群れの来歴を、起きた出来事ごとの一行で持つ。行は知る相手(`knowers`)に当たる人物だけが知る。"""

    __tablename__ = "social_group_history"

    social_group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id"), index=True, nullable=False, sort_order=100)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="起きた時刻。空なら時期が決まっていない(人物役には渡さない)", sort_order=110)
    description: Mapped[str] = mapped_column(String, nullable=False, comment="起きたこと・決まったこと", sort_order=120)

    group: Mapped[SocialGroup] = relationship(back_populates="histories", lazy="noload")
    knowers: Mapped[list["SocialGroupHistoryKnower"]] = relationship(
        back_populates="history", lazy="selectin", cascade="all, delete-orphan", order_by="SocialGroupHistoryKnower.id")

    def covers(self, time: Stamp) -> bool:
        return self.start is not None and self.start <= time


class SocialGroupHistoryKnower(KnowerMixin, Base):
    """群れの来歴の行を知る相手。"""

    __tablename__ = "social_group_history_knower"
    __table_args__ = _knower_args("social_group_history_id")

    social_group_history_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group_history.id"), index=True, nullable=False, sort_order=100)

    history: Mapped[SocialGroupHistory] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


class SocialGroupMember(ContentBase):
    """人物 × 群れの一続きの所属を一行で持つ。役・序列が変わっても行は変えず、子の `terms` に積む。

    所属を知るのは、本人と、知る相手(`knowers`)の行の人物だけ。同じ群れの成員でも、行が無ければ知らない
    (隠した所属は、知る相手を足さないことで表す)。抜けても、ルールとの結び(`SocialGroupNormCharacter`)は別に読む。
    """

    __tablename__ = "social_group_member"
    __table_args__ = (_span_check("social_group_member"),)

    TEXT_COLUMNS = ("text",)

    social_group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id"), index=True, nullable=False, comment="属する群れ", sort_order=100)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="属する人物", sort_order=110)
    text: Mapped[str | None] = mapped_column(String, comment="群れの中での立場の説明", sort_order=120)
    start: Mapped[Stamp | None] = mapped_column(StampType, comment="加わった時刻。空なら時期が決まっていない", sort_order=130)
    end: Mapped[Stamp | None] = mapped_column(StampType, comment="抜けた時刻(この時刻からは属さない)。空ならまだ属している",
                                              sort_order=140)

    group: Mapped[SocialGroup] = relationship(lazy="noload")
    character: Mapped["Character"] = relationship(lazy="noload")

    CHILD_LISTS = ("terms", "knowers", "histories")

    terms: Mapped[list["SocialGroupMemberTerm"]] = relationship(
        back_populates="member", lazy="selectin", cascade="all, delete-orphan",
        order_by="SocialGroupMemberTerm.start.desc().nulls_last()",
        doc="所属の中の役・序列・内輪かを、期間ごとに一行で持つ。役が変わったら前の行を閉じて新しい行を足す")
    knowers: Mapped[list["SocialGroupMemberKnower"]] = relationship(
        back_populates="member", lazy="selectin", cascade="all, delete-orphan", order_by="SocialGroupMemberKnower.id",
        doc="この所属を知る人物と、知った時刻。本人は行が無くても知る")
    histories: Mapped[list["SocialGroupMemberHistory"]] = relationship(
        back_populates="member", lazy="selectin", cascade="all, delete-orphan",
        order_by="SocialGroupMemberHistory.start.desc().nulls_last()",
        doc="所属の中の功・背き・処分・貸し・借りを、出来事ごとに一行で持つ。行は知る相手だけが知る")


class SocialGroupMemberTerm(Base):
    """所属の中の役と序列を、期間ごとに一行で持つ。"""

    __tablename__ = "social_group_member_term"
    __table_args__ = (_span_check("social_group_member_term"),)

    social_group_member_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group_member.id"), index=True, nullable=False, sort_order=100)
    role: Mapped[str] = mapped_column(String, nullable=False, comment="役(父・長女・リーダー・斥候・カポ・領主)", sort_order=110)
    rank: Mapped[int | None] = mapped_column(
        Integer, comment="序列。1 が頭で、数が大きいほど下。同じ数は同格。空なら序列の外", sort_order=120)
    inner: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false",
        comment="内輪か(群れの中の立場の印。何を知るかは知る相手の行で決まる)", sort_order=130)
    start: Mapped[Stamp | None] = mapped_column(StampType, comment="この役に就いた時刻", sort_order=140)
    end: Mapped[Stamp | None] = mapped_column(StampType, comment="この役を離れた時刻。空ならまだ就いている", sort_order=150)

    member: Mapped[SocialGroupMember] = relationship(back_populates="terms", lazy="noload")


class SocialGroupMemberKnower(KnowerMixin, Base):
    """所属を知る相手。本人のほかは、この行に当たる人物だけが所属を知る。"""

    __tablename__ = "social_group_member_knower"
    __table_args__ = _knower_args("social_group_member_id")

    social_group_member_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group_member.id"), index=True, nullable=False, sort_order=100)

    member: Mapped[SocialGroupMember] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


class SocialGroupMemberHistory(Base):
    """所属の来歴(功・背き・処分・貸し・借り)を、出来事ごとの一行で持つ。行は知る相手だけが知る。"""

    __tablename__ = "social_group_member_history"

    social_group_member_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group_member.id"), index=True, nullable=False, sort_order=100)
    kind: Mapped[str] = mapped_column(
        String, nullable=False, default="出来事", server_default="出来事",
        comment="種別。功・背き・処分・貸し・借り・出来事", sort_order=110)
    start: Mapped[Stamp | None] = mapped_column(
        StampType, comment="起きた時刻。空なら時期が決まっていない(人物役には渡さない)", sort_order=120)
    description: Mapped[str] = mapped_column(String, nullable=False, comment="起きたこと", sort_order=130)

    member: Mapped[SocialGroupMember] = relationship(back_populates="histories", lazy="noload")
    knowers: Mapped[list["SocialGroupMemberHistoryKnower"]] = relationship(
        back_populates="history", lazy="selectin", cascade="all, delete-orphan",
        order_by="SocialGroupMemberHistoryKnower.id")

    def covers(self, time: Stamp) -> bool:
        return self.start is not None and self.start <= time


class SocialGroupMemberHistoryKnower(KnowerMixin, Base):
    """所属の来歴の行を知る相手。"""

    __tablename__ = "social_group_member_history_knower"
    __table_args__ = _knower_args("social_group_member_history_id")

    social_group_member_history_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group_member_history.id"), index=True, nullable=False, sort_order=100)

    history: Mapped[SocialGroupMemberHistory] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


class SocialGroupNorm(ContentBase):
    """群れのルール(掟・作法・禁忌・しがらみ・方針)。

    ルールが掛かるのは、結びの行(`characters`)のある人物だけ。成員だから掛かる、という読み方はしない。
    言い回しの直しはこの行を直す(閉じて足さない)。行を閉じるのは、ルールがなくなったときだけ。
    """

    __tablename__ = "social_group_norm"
    __table_args__ = (_span_check("social_group_norm"),)

    TEXT_COLUMNS = ("text", "sanction")

    social_group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id"), index=True, nullable=False, comment="ルールを持つ群れ", sort_order=100)
    kind: Mapped[str] = mapped_column(
        String, nullable=False, default="掟", server_default="掟",
        comment="種別。掟・作法・禁忌・しがらみ・方針(いま群れが成員に求めていること)", sort_order=110)
    enforcement: Mapped[str | None] = _level_column(
        "強制度。空なら並。無: だれも咎めない / 低: 陰口・白い目 / 並: 叱責・罰 / 高: 外される・重い罰 / 必: 必ず見つかり逃れられない", 120)
    situation: Mapped[str | None] = mapped_column(String, comment="効く場面。空ならいつも", sort_order=130)
    text: Mapped[str] = mapped_column(String, nullable=False, comment="求められる振る舞い・してはならないこと", sort_order=140)
    sanction: Mapped[str | None] = mapped_column(String, comment="破ったときの扱い", sort_order=150)
    start: Mapped[Stamp | None] = mapped_column(StampType, comment="効き始めた時刻", sort_order=160)
    end: Mapped[Stamp | None] = mapped_column(StampType, comment="なくなった時刻。空ならまだ効く", sort_order=170)

    group: Mapped[SocialGroup] = relationship(lazy="noload")

    CHILD_LISTS = ("characters",)

    characters: Mapped[list["SocialGroupNormCharacter"]] = relationship(
        back_populates="norm", lazy="selectin", cascade="all, delete-orphan",
        order_by="SocialGroupNormCharacter.start.desc().nulls_last()",
        doc="このルールに縛られる人物と、その忠実度を、期間ごとに一行で持つ。行の無い人物には掛からない")


class SocialGroupNormCharacter(Base):
    """人物とルールの結び(忠実度・しがらみ)。群れを抜けても、行が開いていれば縛られる。"""

    __tablename__ = "social_group_norm_character"
    __table_args__ = (_span_check("social_group_norm_character"),)

    social_group_norm_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group_norm.id"), index=True, nullable=False, comment="ルール", sort_order=100)
    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="縛られる人物", sort_order=110)
    fidelity: Mapped[str | None] = _level_column(
        "忠実度。空なら並。無: 守る気が無い / 低: 都合が悪ければ破る / 並: ふつうに守る / 高: 損をしても守る / 必: 命が懸かっても守る", 120)
    text: Mapped[str | None] = mapped_column(
        String, comment="なぜそう受け止めているか(恩義・恐れ・誇り・反発)。本人の人物役にだけ渡す", sort_order=130)
    start: Mapped[Stamp | None] = mapped_column(StampType, comment="縛られ始めた時刻", sort_order=140)
    end: Mapped[Stamp | None] = mapped_column(StampType, comment="縛りが解けた・受け止め方が変わった時刻", sort_order=150)

    norm: Mapped[SocialGroupNorm] = relationship(back_populates="characters", lazy="noload")
    character: Mapped["Character"] = relationship(lazy="noload")


class SocialGroupTie(ContentBase):
    """群れどうしの線(同盟・敵対・取引)。上下(`SocialGroupParent`)とは別に持つ。知るのは知る相手の行の人物だけ。"""

    __tablename__ = "social_group_tie"
    __table_args__ = (_span_check("social_group_tie"),)

    TEXT_COLUMNS = ("text",)

    social_group_1_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id"), index=True, nullable=False, comment="線の主体の群れ", sort_order=100)
    social_group_2_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id"), index=True, nullable=False, comment="線の相手の群れ", sort_order=110)
    relation: Mapped[str] = mapped_column(
        String, nullable=False, comment="線の短い名(金を出す寄合・取引先・刃物の線の向こう)", sort_order=120)
    stance: Mapped[str] = mapped_column(
        String, nullable=False, default="中立", server_default="中立",
        comment="social_group_1 から見た向き。味方・中立・敵", sort_order=130)
    text: Mapped[str | None] = mapped_column(
        String, comment="線の中身と、成員が相手の群れの者にどう振る舞うか", sort_order=140)
    start: Mapped[Stamp | None] = mapped_column(StampType, comment="線の始まり", sort_order=150)
    end: Mapped[Stamp | None] = mapped_column(StampType, comment="線の終わり。空ならまだ続く", sort_order=160)

    group_1: Mapped[SocialGroup] = relationship(foreign_keys="SocialGroupTie.social_group_1_id", lazy="noload")
    group_2: Mapped[SocialGroup] = relationship(foreign_keys="SocialGroupTie.social_group_2_id", lazy="noload")

    CHILD_LISTS = ("knowers",)

    knowers: Mapped[list["SocialGroupTieKnower"]] = relationship(
        back_populates="tie", lazy="selectin", cascade="all, delete-orphan", order_by="SocialGroupTieKnower.id",
        doc="この線を知る人物と、知った時刻")


class SocialGroupTieKnower(KnowerMixin, Base):
    """群れどうしの線を知る相手。"""

    __tablename__ = "social_group_tie_knower"
    __table_args__ = _knower_args("social_group_tie_id")

    social_group_tie_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group_tie.id"), index=True, nullable=False, sort_order=100)

    tie: Mapped[SocialGroupTie] = relationship(back_populates="knowers", lazy="noload")
    knower: Mapped["Character"] = relationship(lazy="noload")


class SocialGroupView(ContentBase):
    """成員でない人物が、群れをどの名で知り、どう見ているか。人ごとに違う見方だけを置く
    (住人が皆知る表の顔は `SocialGroup.known_location_id` で配る)。本人の人物役にだけ渡す。"""

    __tablename__ = "social_group_view"
    __table_args__ = (_span_check("social_group_view"),)

    TEXT_COLUMNS = ("text",)

    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="群れを外から見る人物", sort_order=100)
    social_group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("social_group.id"), index=True, nullable=False, comment="見られる群れ", sort_order=110)
    custom_stamp_id: Mapped[int] = _calendar_column(115)
    called: Mapped[str | None] = mapped_column(
        String, comment="この人物が知っている呼び名。空なら public_name、それも空なら name", sort_order=120)
    relation: Mapped[str] = mapped_column(
        String, nullable=False, comment="群れへの間柄の短い名(噂に聞く・得意先・目の敵)", sort_order=130)
    text: Mapped[str | None] = mapped_column(String, comment="この人物が知っている群れの姿と態度", sort_order=140)
    start: Mapped[Stamp | None] = mapped_column(StampType, comment="知り始めた時刻", sort_order=150)
    end: Mapped[Stamp | None] = mapped_column(StampType, comment="見方が変わって終わる時刻。空ならまだ続く", sort_order=160)

    character: Mapped["Character"] = relationship(lazy="noload")
    group: Mapped[SocialGroup] = relationship(lazy="noload")


# 暦(`custom_stamp_id`)を持つ持ち主の行の表
# 話の暦は話のプロットの暦
CALENDAR_OWNERS: tuple[type[Base], ...] = (
    Plot, Event, Character, Idea, Location, CharacterRelation, SocialGroup, SocialGroupView)


@cache
def _stamp_keys(model: type) -> tuple[str, ...]:
    return tuple(attr.key for attr in sa_inspect(model).column_attrs if isinstance(attr.columns[0].type, StampType))


def _calendar_range(s: Session, custom_stamp_id: int) -> tuple[Stamp, Stamp] | None:
    """その暦の話・出来事の時刻の範囲(db にある値)。"""
    found: list[Stamp] = []
    with s.no_autoflush:
        # 話の時刻・暦は話のプロットの列
        for query in (select(func.min(Plot.start), func.max(Plot.start)).join(Episode, Episode.plot_id == Plot.id)
                      .where(Plot.custom_stamp_id == custom_stamp_id),
                      select(func.min(Event.time), func.max(Event.time)).where(Event.custom_stamp_id == custom_stamp_id)):
            found += [value for value in s.execute(query).one() if value is not None]
    return (min(found), max(found)) if found else None


@event.listens_for(Session, "before_flush")
def _refuse_misread_times(s: Session, _flush_context, _instances) -> None:
    """西暦の表記を暦の表記として渡した時刻を書かない(暦を立てずに読んだ時刻を写すと、遠い先に入るので)。"""
    scope = story_scope.current()
    if active_calendar() is None or scope is None or scope.custom_stamp_id is None:
        return
    written = [(row, key, value) for row in [*s.new, *s.dirty] for key in _stamp_keys(type(row))
               for value in sa_inspect(row).attrs[key].history.added if isinstance(value, Stamp)]
    window = _calendar_range(s, scope.custom_stamp_id) if written else None
    if window is None:
        return
    for row, key, value in written:
        western = misread_western(value, *window)
        if western is not None:
            raise StampError(
                f"{row.__tablename__}.{key} の {value} は、この暦の話・出来事({window[0]}〜{window[1]})から遠く外れる。"
                f"西暦の表記を渡したなら、{western} か {western.to_int()} で渡す")


class NarouPart(Base):
    """小説家になろうに投稿した部分と話の結び。投稿してもこの表だけを書き、話の行(updated_at)には触れない。"""

    __tablename__ = "narou_part"

    episode_id: Mapped[int] = mapped_column(Integer, ForeignKey("episode.id"), unique=True, sort_order=100)
    novel_data_id: Mapped[int] = mapped_column(
        Integer, unique=True, comment="部分の番号(部分の管理画面の URL の noveldataid)", sort_order=110)
    posted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        comment="最後に投稿・書き換えた時刻。話の updated_at の方が新しければ、投稿のあとに話を直していて、なろうが古い",
        sort_order=120)


class ExpansionMode(enum.StrEnum):
    # 作者の一言から AI が枝葉を広げる(スキル `expand`)
    AUTHOR = "author"
    # 人物が一日を一時間ずつ動く(`SimulateDay`)
    CHARACTER = "character"


class ExpansionStatus(enum.StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class Expansion(Base):
    """世界の展開の一回(`.docs/world-expansion.md`)。その中で足した出来事は `Event.expansion_id` で指す。"""

    __tablename__ = "expansion"

    mode: Mapped[str] = mapped_column(String, nullable=False, comment="作者モード(author)か人物モード(character)か", sort_order=100)
    prompt: Mapped[str] = mapped_column(
        String, nullable=False, default="", server_default="",
        comment="作者の一言(作者モード)か、人物の狙い(人物モード)。作者の一言は本筋の正として、後の展開のつじつま合わせでも読む",
        sort_order=110)
    story_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("story.id"), index=True, comment="どの作品の枝か。空なら作品を限らない", sort_order=120)
    actor_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, comment="人物モードで動いた人物", sort_order=130)
    time: Mapped[Stamp | None] = mapped_column(StampType, comment="展開の時刻(一言の時刻・人物が動いた時刻)", sort_order=140)
    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("location.id"), comment="展開の場所", sort_order=150)
    status: Mapped[str] = mapped_column(
        String, nullable=False, default=ExpansionStatus.RUNNING.value, server_default=ExpansionStatus.RUNNING.value,
        comment="running / done / failed", sort_order=160)
    summary: Mapped[str] = mapped_column(
        String, nullable=False, default="", server_default="", comment="何を足し・直したかの要約", sort_order=10000)

    events: Mapped[list["Event"]] = relationship(lazy="noload", viewonly=True, order_by="Event.time")


class EventAction(TextBase):
    """人物の一日の行動(`SimulateDay`)を、暦の一時間ごとに一行で持つ。

    人物モードが人物を一時間ずつ動かして足し、一日の終わりに、その日の行動から人物の一日の出来事を一件まとめる。
    同じ時刻に同じ場所にいた人物の行は、互いの行動を受けて動いた結果になる。行は足すだけで、直さない。
    """

    __tablename__ = "event_action"

    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="動いた人物", sort_order=100)
    expansion_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("expansion.id"), index=True, comment="この行を足した展開(人物の一日)", sort_order=110)
    time: Mapped[Stamp] = mapped_column(StampType, nullable=False, index=True, comment="その一時間の始まり", sort_order=120)
    location_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("location.id"), index=True, nullable=False, comment="その一時間を過ごした場所", sort_order=130)
    kind: Mapped[str] = mapped_column(
        String, nullable=False, comment="行動の種別(眠る・食べる・働く・用事・話す・休む・予定など)", sort_order=140)
    speech: Mapped[str | None] = mapped_column(String, comment="口にした言葉", sort_order=150)
    thought: Mapped[str | None] = mapped_column(String, comment="内心。本人にしか見えない", sort_order=160)
    sleepiness: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="その一時間を終えたときの眠気(0〜100)", sort_order=170)
    hunger: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="その一時間を終えたときの空腹(0〜100)", sort_order=180)
    desire: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="その一時間を終えたときの、人と触れ合いたい欲(0〜100)", sort_order=183)
    load: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="その一時間の行動量(外に出た・戦った・働いた・傷つけた・人を変えたの重みの和)",
        sort_order=186)
    fixed_event_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("event.id"), index=True,
        comment="出来事の予定で決まった一時間なら、その出来事", sort_order=190)
    fixed_episode_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("episode.id"), index=True,
        comment="話の予定で決まった一時間なら、その話", sort_order=200)
    text: Mapped[str] = mapped_column(String, nullable=False, comment="その一時間にしたこと", sort_order=10000)


class CharacterDay(Base):
    """人物の一日ごとの、欲の満ち足り方と行動量(`SimulateDay`)。

    満ち足りなかった欲は次の日に強く働き、`DAY_LOOKBACK_DAYS` 日さかのぼった不足の和で、欲を満たしたいモチベーションを足す・強める・終える。
    行動量の `DAY_LOOKBACK_DAYS` 日の和が、行動力で決まる上限に近づくほど、人物は休みがちになる。行は足すだけで、直さない。
    """

    __tablename__ = "character_day"
    __table_args__ = (UniqueConstraint("character_id", "date"),)

    character_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("character.id"), index=True, nullable=False, comment="人物", sort_order=100)
    expansion_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("expansion.id"), index=True, comment="この行を足した展開(人物の一日)", sort_order=110)
    date: Mapped[Stamp] = mapped_column(StampType, nullable=False, index=True, comment="その日の 0 時", sort_order=120)
    food: Mapped[int] = mapped_column(Integer, nullable=False, comment="食欲の満ち足り方(0〜100)", sort_order=130)
    sleep: Mapped[int] = mapped_column(Integer, nullable=False, comment="睡眠欲の満ち足り方(0〜100)", sort_order=140)
    touch: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="人と触れ合いたい欲(性欲)の満ち足り方(0〜100)", sort_order=150)
    load: Mapped[int] = mapped_column(Integer, nullable=False, comment="その日の行動量", sort_order=160)
    bedtime: Mapped[int] = mapped_column(
        Integer, nullable=False,
        comment="その夜に眠った時刻(その日の一時間の番号。一日の時間の数以上なら、日付が変わってから眠った)", sort_order=170)


def _install_row_hooks() -> None:
    # 展開の結びと文の履歴は表の定義を使うので、ここで読み込む(どちらも `db.schema` を読むので、上で import すると輪になる)
    from db import expansion_link, text_history

    expansion_link.install()
    text_history.install()


# ローカル版(AWS を使わない。`.docs/local.md`)は、`.env` から読む
local_env.load()
# 読み書きする db の SQLAlchemy の URL。手元は踏み台越しの RDS(`tool.aws.rds --serve`)、Lambda は VPC の中の RDS、
# テストは手元の PostGIS(`tool.test`)を指す。web のセッションは db に繋がず表の定義だけを使うので、無くても import はできる
DATABASE_URL = os.environ.get("DEM_DATABASE_URL") or None
# RDS の IAM データベース認証で繋ぐか(パスワードの代わりに、接続のたびにトークンを作る)
DATABASE_IAM_AUTH = os.environ.get("DEM_DATABASE_IAM_AUTH") == "1"
# 手元の転送(127.0.0.1)越しに IAM 認証で繋ぐとき、トークンは RDS の本来のエンドポイントに宛てて作る。その在りかの SSM パラメータ
_RDS_ENDPOINT_PARAMETERS = ("/novel/db/endpoint", "/novel/db/port")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
# 手元の転送は 1 時間ごとに切れ、張り直すあいだの数秒は接続を断る。繋ぐのをこの秒数まで待つ
_TUNNEL_WAIT_SECONDS = 15


# `seed_master_rows` が行を入れる表。作ったばかりの db でも行があるので、db が空かを見るときは数えない
SEEDED_TABLES = frozenset({"personality_level", "custom_stamp"})


def seed_master_rows(engine) -> None:
    with Session(engine) as s:
        s.add_all(PersonalityLevelOption(id=id_, name=name)
                  for name, id_ in _PERSONALITY_LEVEL_IDS.items())
        s.add(CustomStamp(name=WESTERN_STAMP_NAME, offset=Stamp.western(1)))
        s.commit()


def database_url() -> str:
    if not DATABASE_URL:
        raise RuntimeError("DEM_DATABASE_URL が無い。手元は `tool.aws.rds --serve` の転送と、"
                           "SessionStart フックか .vscode が渡す DEM_DATABASE_URL で RDS に繋ぐ(.claude/docs/setup.md)。"
                           "AWS を使わないなら `python -m tool.local.setup` で手元の db を用意する(.docs/local.md)")
    return DATABASE_URL


def make_url_engine(url: str, iam_auth: bool = False):
    if make_url(url).get_backend_name() == "sqlite":
        return create_engine(url)
    # Lambda は凍結をはさんで接続を使い回し、手元の転送は 1 時間で張り直すので、切れた接続を使う前に確かめる
    engine = create_engine(url, pool_pre_ping=True, pool_recycle=300)
    if iam_auth:
        _use_iam_auth_token(engine)
    return engine


def _use_iam_auth_token(engine) -> None:
    # RDS の IAM データベース認証のトークンは 15 分で切れるので、接続を張るたびに作る。
    # 署名は手元で作るので、NAT の無い VPC の中の Lambda からでも外へ出ずに済む。
    # トークンは rds-db の SigV4 の署名付き URL(boto3 の generate_db_auth_token と同じもの)。boto3 の client を作ると
    # rds のサービスの定義まで読み込み、Lambda のコールドスタートが延びるので、botocore の署名だけで作る
    import botocore.session
    from botocore.auth import SigV4QueryAuth
    from botocore.awsrequest import AWSRequest

    aws = botocore.session.get_session()
    region = aws.get_config_variable("region")
    signed_for: dict[tuple[str, int], tuple[str, int]] = {}

    def rds_endpoint(host: str, port: int) -> tuple[str, int]:
        if host not in _LOOPBACK_HOSTS:
            return host, port
        if (host, port) not in signed_for:
            import boto3

            values = boto3.client("ssm").get_parameters(Names=list(_RDS_ENDPOINT_PARAMETERS))["Parameters"]
            found = {value["Name"]: value["Value"] for value in values}
            endpoint, rds_port = (found[name] for name in _RDS_ENDPOINT_PARAMETERS)
            signed_for[(host, port)] = (endpoint, int(rds_port))
        return signed_for[(host, port)]

    @event.listens_for(engine, "do_connect")
    def _set_token(dialect, conn_rec, cargs, cparams):
        host, port = rds_endpoint(cparams["host"], int(cparams.get("port", 5432)))
        request = AWSRequest(method="GET", url=f"https://{host}:{port}/?Action=connect&DBUser={quote(cparams['user'])}")
        SigV4QueryAuth(aws.get_credentials().get_frozen_credentials(), "rds-db", region, expires=900).add_auth(request)
        cparams["password"] = str(request.url).removeprefix("https://")
        if cparams["host"] in _LOOPBACK_HOSTS:
            return _connect_through_tunnel(lambda: dialect.connect(*cargs, **cparams), dialect.loaded_dbapi.OperationalError)
        return None


def _connect_through_tunnel(connect, refused: type[Exception], wait_seconds: float = _TUNNEL_WAIT_SECONDS):
    deadline = monotonic() + wait_seconds
    while True:
        try:
            return connect()
        except refused as error:
            # パスワード違いなど、待っても直らない失敗はすぐ返す
            if "refused" not in str(error).lower() or monotonic() >= deadline:
                raise
        sleep(0.5)


def _no_database(*args, **kwargs):
    database_url()


# URL が無ければ、繋いだ時点で database_url() の理由で止まる engine にする
engine = (make_url_engine(DATABASE_URL, iam_auth=DATABASE_IAM_AUTH) if DATABASE_URL
          else create_engine("postgresql+psycopg://", creator=_no_database))


def get_env_session():
    return Session(engine)


_install_row_hooks()
