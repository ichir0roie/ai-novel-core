import enum

from data_access_logic.material import Material, Timestamp


class ForeshadowingRecord(Material):
    id: int
    story_id: int
    name: str
    # 張ったプロット・回収する(した)プロット。決めていなければ空
    planted_plot_id: int | None = None
    payoff_plot_id: int | None = None
    text: str


class ForeshadowingState(enum.StrEnum):
    # 張る話の本文がまだ無い
    UNPLANTED = "unplanted"
    # 張ったが、回収する話を決めていない
    OPEN = "open"
    # 回収する話を決めてあるが、本文がまだ無い
    PLANNED = "planned"
    PAID_OFF = "paid_off"


class ForeshadowingPlot(Material):
    id: int
    name: str
    start: Timestamp | None = None
    episode_id: int | None = None


class ForeshadowingStatus(Material):
    id: int
    name: str
    text: str
    state: ForeshadowingState
    planted: ForeshadowingPlot | None = None
    payoff: ForeshadowingPlot | None = None
