from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.query import common_query
from db.schema import Location, Plot, Story


def load_location_story(s: Session, location_id: int) -> list[Story]:
    """その場所と上位の場所にプロットを置く作品を、上位の場所のプロットを持つものから順に。"""
    common_query.get_row(s, Location, location_id)
    location_ids = [step.id for step in common_query.location_path(s, location_id)]
    depth = {id_: index for index, id_ in enumerate(location_ids)}
    placed = s.execute(select(Plot.story_id, Plot.location_id).where(Plot.location_id.in_(location_ids))).all()
    story_depth: dict[int, int] = {}
    for story_id, location_id in placed:
        story_depth[story_id] = min(story_depth.get(story_id, len(depth)), depth[location_id])
    stories = s.scalars(select(Story).where(Story.id.in_(story_depth)).order_by(Story.id)).all()
    return sorted(stories, key=lambda story: story_depth[story.id])
