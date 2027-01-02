from pydantic import Field

from data_access_logic.material import Form


class ForeshadowingCreateForm(Form):
    name: str = Field(min_length=1)
    story_id: int
    text: str = ""
    planted_plot_id: int | None = None
    payoff_plot_id: int | None = None


class ForeshadowingUpdateForm(Form):
    id: int
    name: str | None = Field(default=None, min_length=1)
    story_id: int | None = None
    text: str | None = None
    planted_plot_id: int | None = None
    payoff_plot_id: int | None = None
