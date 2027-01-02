from typing import Any, ClassVar

from pydantic import Field, computed_field, model_validator
from sqlalchemy.orm import defer, selectinload

from data_access_logic.material import Material, Timestamp
from db.schema import Episode, Plot


class EpisodeHead(Material):
    id: int
    # 話のプロット(一対一)。題・時刻・作品・暦・場所・プロットの文はプロットの口(`CommitPlot`)で直す
    plot_id: int
    story_id: int
    # この行と子の行の時刻を数える暦
    custom_stamp_id: int | None = None
    title: str
    start: Timestamp | None = None
    end: Timestamp | None = None
    location_id: int | None = None
    letters: int
    plot_text: str
    instruction: str = ""


class EpisodeRow(EpisodeHead):
    main_text: str


class EpisodeCharacterLink(Material):
    character_id: int
    mentioned: bool = False


class EpisodeListed(EpisodeHead):
    """一覧に出す話。本文は読まない。"""

    LOAD_OPTIONS: ClassVar[tuple] = (selectinload(Episode.plot).selectinload(Plot.plot_characters), defer(Episode.main_text))

    # 登場人物は話のプロットが持つ
    plot_characters: list[EpisodeCharacterLink] = Field(exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _from_dumped(cls, value: Any) -> Any:
        if isinstance(value, Episode):
            return {**{key: getattr(value, key) for key in cls.model_fields if key != "plot_characters"},
                    "plot_characters": value.plot.plot_characters}
        # API(`/api/steps`)が JSON にして返した形(`character_ids`)からも読み直せるように
        if isinstance(value, dict) and "plot_characters" not in value and "character_ids" in value:
            return {**value, "plot_characters": [
                *({"character_id": character_id} for character_id in value["character_ids"]),
                *({"character_id": character_id, "mentioned": True}
                  for character_id in value.get("mentioned_character_ids", [])),
            ]}
        return value

    @computed_field
    @property
    def character_ids(self) -> list[int]:
        return [link.character_id for link in self.plot_characters if not link.mentioned]

    @computed_field(description="この話に登場せず、プロット・本文に名前が出るだけの人物")
    @property
    def mentioned_character_ids(self) -> list[int]:
        return [link.character_id for link in self.plot_characters if link.mentioned]


class EpisodeRecord(EpisodeListed):
    LOAD_OPTIONS: ClassVar[tuple] = (selectinload(Episode.plot).selectinload(Plot.plot_characters),)

    main_text: str


class LinkedEpisode(Material):
    id: int
    title: str
    start: Timestamp | None = None


class LinkedEvent(Material):
    id: int
    name: str
    time: Timestamp
    end: Timestamp | None = None


class EpisodeEventRecord(Material):
    """話と出来事の結び。どちらの側から引いても読めるよう、両方の頭を添える。"""

    id: int
    use: str
    episode: LinkedEpisode
    event: LinkedEvent
