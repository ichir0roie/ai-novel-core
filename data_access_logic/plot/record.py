from typing import Any, ClassVar

from pydantic import Field, computed_field, model_validator
from sqlalchemy.orm import selectinload

from data_access_logic.material import Material, Timestamp
from db.schema import Plot


class PlotCharacterLink(Material):
    character_id: int
    mentioned: bool = False


class PlotHead(Material):
    id: int
    origin: str = "user"
    story_id: int
    custom_stamp_id: int | None = None
    name: str
    start: Timestamp | None = None
    end: Timestamp | None = None
    parent_plot_id: int | None = None
    location_id: int | None = None


class PlotRecord(PlotHead):
    LOAD_OPTIONS: ClassVar[tuple] = (selectinload(Plot.plot_characters), selectinload(Plot.episodes))

    text: str
    plot_characters: list[PlotCharacterLink] = Field(exclude=True)
    # プロットから作った話(id の順)
    episode_ids: list[int] = []

    @model_validator(mode="before")
    @classmethod
    def _from_row(cls, value: Any) -> Any:
        if isinstance(value, Plot):
            return {**{key: getattr(value, key) for key in (*PlotHead.model_fields, "text", "plot_characters")},
                    "episode_ids": [episode.id for episode in value.episodes]}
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

    @computed_field(description="登場せず、名前だけ出る人物")
    @property
    def mentioned_character_ids(self) -> list[int]:
        return [link.character_id for link in self.plot_characters if link.mentioned]


class DeletedPlot(Material):
    id: int
    name: str
