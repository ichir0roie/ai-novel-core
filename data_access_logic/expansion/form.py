from typing import Literal

from data_access_logic.material import Form, Timestamp
from db.schema import ExpansionMode


class ExpansionCreateForm(Form):
    mode: ExpansionMode
    # 作者の一言(作者モード)か、人物の狙い(人物モード)
    prompt: str = ""
    story_id: int | None = None
    actor_id: int | None = None
    time: Timestamp | None = None
    location_id: int | None = None


class ExpansionFinishForm(Form):
    id: int
    # 何を足し・直したかの要約
    summary: str = ""
    status: Literal["done", "failed"] = "done"
