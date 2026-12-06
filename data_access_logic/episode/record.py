from typing import Any, ClassVar

from pydantic import Field, computed_field, model_validator
from sqlalchemy.orm import selectinload

from data_access_logic.material import Material, Timestamp
from db.schema import Episode, Plot


class EpisodeHead(Material):
    id: int
    origin: str = "user"
    story_id: int
    # この行と子の行の時刻を数える暦
    custom_stamp_id: int | None = None
    title: str
    start: Timestamp | None = None
    end: Timestamp | None = None
    viewpoint_character_id: int | None = None
    location_id: int | None = None
    letters: int
    plot_text: str
    instruction: str = ""


class EpisodeRow(EpisodeHead):
    main_text: str


class EpisodeCharacterLink(Material):
    character_id: int
    mentioned: bool = False


class EpisodeRecord(EpisodeRow):
    LOAD_OPTIONS: ClassVar[tuple] = (selectinload(Episode.plot).selectinload(Plot.plot_characters),)

    plot_id: int | None = None
    # 登場人物は話のプロットが持つ
    plot_characters: list[EpisodeCharacterLink] = Field(exclude=True)

    @model_validator(mode="before")
    @classmethod
    def _from_dumped(cls, value: Any) -> Any:
        if isinstance(value, Episode):
            return {**{key: getattr(value, key) for key in EpisodeRow.model_fields}, "plot_id": value.plot_id,
                    "plot_characters": value.plot.plot_characters if value.plot is not None else []}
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
    origin: str
    use: str
    episode: LinkedEpisode
    event: LinkedEvent
