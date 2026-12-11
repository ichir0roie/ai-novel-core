from typing import Annotated

from pydantic import Field

from data_access_logic.material import Form, References, Timestamp


class PlotForm(Form):
    """`id` を渡せばそのプロットの渡した欄だけを直し、省けば `story_id` の作品に新しいプロットを足す。"""

    id: int | None = None
    story_id: Annotated[int | None, References("story")] = None
    custom_stamp_id: Annotated[int | None, References("custom_stamp")] = Field(
        default=None, description="この行の時刻を数える暦。足すとき省けば作品の暦")
    name: str | None = None
    text: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    # 渡すと親のプロットをまるごと置き換える。一つの場面がいくつかの流れに属すこともある
    parent_plot_ids: Annotated[list[int] | None, References("plot")] = Field(
        default=None, description="上位のプロット(このプロットを含む大きな流れ)の id")
    location_id: Annotated[int | None, References("location")] = None
    # 渡すと登場人物をまるごと置き換える
    character_ids: Annotated[list[int] | None, References("character")] = Field(default=None, description="登場人物の id")
    # 渡すと名前だけ出る人物をまるごと置き換える
    mentioned_character_ids: Annotated[list[int] | None, References("character")] = Field(
        default=None, description="登場せず、名前だけ出る人物の id")
    # 渡すと結んだ群れをまるごと置き換える
    social_group_ids: Annotated[list[int] | None, References("social_group")] = Field(
        default=None, description="この筋で動く群れの id")


class PlotCreateForm(PlotForm):
    """新しいプロットを足すときの `PlotForm`(GUI の足す画面が必須の欄を示すのに使う)。"""

    id: None = None
    story_id: Annotated[int, References("story")] = Field(...)
