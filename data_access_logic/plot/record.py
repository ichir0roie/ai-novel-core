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
    story_id: int
    custom_stamp_id: int | None = None
    name: str
    start: Timestamp | None = None
    end: Timestamp | None = None
    location_id: int | None = None


class PlotRecord(PlotHead):
    LOAD_OPTIONS: ClassVar[tuple] = (
        selectinload(Plot.parent_links), selectinload(Plot.plot_characters), selectinload(Plot.plot_social_groups),
        selectinload(Plot.episode))

    text: str
    # 親のプロット(結んだ順)
    parent_plot_ids: list[int] = []
    plot_characters: list[PlotCharacterLink] = Field(exclude=True)
    # この筋で動く群れ(結んだ順)
    social_group_ids: list[int] = []
    # プロットから作った話(話とプロットは一対一)
    episode_id: int | None = None

    @model_validator(mode="before")
    @classmethod
    def _from_row(cls, value: Any) -> Any:
        if isinstance(value, Plot):
            return {**{key: getattr(value, key) for key in (*PlotHead.model_fields, "text", "plot_characters")},
                    "parent_plot_ids": [link.parent_plot_id for link in value.parent_links],
                    "social_group_ids": [link.social_group_id for link in value.plot_social_groups],
                    "episode_id": None if value.episode is None else value.episode.id}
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


class SimilarPlot(Material):
    # 意味の近さ(0〜1)
    similarity: float
    plot: PlotRecord


class DeletedPlot(Material):
    id: int
    name: str
