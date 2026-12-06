from typing import Annotated

from pydantic import Field, model_validator
from data_access_logic.material import Form, References, Timestamp
from db.schema import EpisodeEventUse


class EpisodeCommitForm(Form):
    """`id` を渡せばその話の渡した欄だけを直し、省けば `story_id` の作品に新しい話を足す。"""

    id: int | None = None
    story_id: int | None = None
    custom_stamp_id: Annotated[int | None, References("custom_stamp")] = Field(
        default=None, description="この行の時刻を数える暦。足すとき省けば作品の暦")
    title: str | None = None
    # 話のプロット(`plot`)の文。プロットがまだ無ければ、話の作品・時刻で足して結ぶ
    plot_text: str | None = None
    main_text: str | None = None
    # この話の本文・プロットを書くときに足す指示
    instruction: str | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    viewpoint_character_id: int | None = None
    # 話のプロットの場所
    location_id: Annotated[int | None, References("location")] = None
    # 渡すと話のプロットの登場人物(`plot_character`)をまるごと置き換える
    character_ids: Annotated[list[int] | None, References("character")] = Field(
        default=None, description="登場人物の id")

    @model_validator(mode="after")
    def _story_of_new_episode(self) -> "EpisodeCommitForm":
        if self.id is None and self.story_id is None:
            raise ValueError("story_id は必須(id を渡さず新しい話を足すとき)")
        return self


class EpisodeReviseForm(Form):
    """本文のある話の本文を直す(推敲)。時刻・登場人物・場所は変えない。"""

    id: int
    main_text: str
    # 推敲の覚えを足したプロット。渡さなければそのまま
    plot_text: str | None = None
    # 題を直したときだけ渡す
    title: str | None = None


class EpisodeEventLinkForm(Form):
    """話に結ぶ出来事と、その使い方。"""

    event_id: Annotated[int, References("event")]
    use: EpisodeEventUse = EpisodeEventUse.PREMISE


class EpisodeCreateForm(EpisodeCommitForm):
    """新しい話を足すときの `EpisodeCommitForm`(GUI の足す画面が必須の欄を示すのに使う)。"""

    id: None = None
    story_id: int = Field(...)



