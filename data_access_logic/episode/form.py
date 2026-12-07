from typing import Annotated

from pydantic import Field, model_validator
from data_access_logic.material import Form, References
from db.schema import EpisodeEventUse


class EpisodeCommitForm(Form):
    """`id` を渡せばその話の渡した欄だけを直し、省けば `plot_id` のプロットから新しい話を作る。
    話の口はプロットを書かない。題・時刻・作品・暦・プロットの文・場所・登場人物はプロットの口(`CommitPlot`)で書く。"""

    id: int | None = None
    # 話を作るプロット(話の付いていないプロット。話とプロットは一対一)。作ったあとは付け替えない
    plot_id: Annotated[int | None, References("plot")] = Field(default=None, description="話を作るプロット")
    main_text: str | None = None
    # この話の本文・プロットを書くときに足す指示
    instruction: str | None = None
    viewpoint_character_id: int | None = None

    @model_validator(mode="after")
    def _plot_of_new_episode(self) -> "EpisodeCommitForm":
        if self.id is None and self.plot_id is None:
            raise ValueError("plot_id は必須(id を渡さず新しい話を作るとき。話はプロットから作る)")
        if self.id is not None and self.plot_id is not None:
            raise ValueError("話のプロットは付け替えない(plot_id は新しい話を作るときだけ渡す)")
        return self


class EpisodeReviseForm(Form):
    """本文のある話の本文を直す(推敲)。プロットは直さない(直すならプロットの口 `CommitPlot` で)。"""

    id: int
    main_text: str


class EpisodeEventLinkForm(Form):
    """話に結ぶ出来事と、その使い方。"""

    event_id: Annotated[int, References("event")]
    use: EpisodeEventUse = EpisodeEventUse.PREMISE


class EpisodeCreateForm(EpisodeCommitForm):
    """新しい話を作るときの `EpisodeCommitForm`(GUI の表の口が必須の欄を示すのに使う)。"""

    id: None = None
    plot_id: Annotated[int, References("plot")] = Field(..., description="話を作るプロット")



