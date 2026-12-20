#!/usr/bin/env python3
"""アイデアの db の段(`data_access_logic/step.py`)。流れ(`data_access_logic/flows/`)が、手元では自分のセッションで、web のセッションでは API 越しに呼ぶ。"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.orm import Session

from data_access_logic.idea.context import resolve_ideas as resolve
from data_access_logic.idea.models import IdeaContextMaterial, IdeaDraft, QueryVectors
from data_access_logic.step import db_step
from db.stamp import Stamp


class ResolveForm(BaseModel):
    # AI が挙げた、アイデアと照らす語
    keywords: list[IdeaDraft]
    location_id: int | None
    time: Stamp | None
    # 語と同じ順の問いのベクトル(`flows/embedding.query_vectors`)。無ければ名前の一致だけで照らす
    query_vectors: QueryVectors | None = None


@db_step
def resolve_ideas(s: Session, form: ResolveForm) -> IdeaContextMaterial:
    """当たらなかった造語は候補として足す(この段の終わりに確定する)。"""
    return resolve(s, form.keywords, form.location_id, form.time, query_vectors=form.query_vectors)
