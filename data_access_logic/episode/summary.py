"""話の本文の要約(`episode_summary`)。居合わせた人物役が、前の話を覚えている形で読む。

話のあとの差分の来歴は、本人が変わったこと(境遇・持ち物・知った秘密)だけにし、話の中でしたことの流れはこの要約で受け継ぐ。
要約は場面ごとに、その場に居合わせた人物と、起きたこと・交わした言葉を書く。人物役は、自分のいた場面だけを覚えている
ものとして読む。胸の内は書かない(人物役に、ほかの人物の内心が漏れないように)。
"""
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ai.instructions.materials import SUMMARY_GUIDE
from data_access_logic.ai_client import AIClient
from data_access_logic.event.models import EventSummaryDraft
from data_access_logic.material import Material, Timestamp
from db.schema import Episode, EpisodeSummary, StyleScope, summary_source_hash


class EpisodeSummarySource(Material):
    id: int
    title: str
    start: Timestamp | None = None
    main_text: str
    source_hash: str

    def for_prompt(self) -> str:
        # 時刻は渡さない(要約に年・日付を書き写させない)
        return f"題: {self.title}\n本文:\n{self.main_text}"


class EpisodeSummaryText(Material):
    episode_id: int
    text: str


def summary_draft(ai: AIClient, source: EpisodeSummarySource) -> EventSummaryDraft | None:
    prompt = "\n".join([source.for_prompt(), "この話を要約する。"])
    return ai.generate(prompt, EventSummaryDraft, system=SUMMARY_GUIDE, style_scope=StyleScope.EVENT)


def stale_sources(s: Session, episode_ids: list[int] | None) -> list[EpisodeSummarySource]:
    """本文があるのに、要約が無いか本文と食い違っている話。`episode_ids` を省けばすべての話から。"""
    query = (select(Episode).options(selectinload(Episode.summary)).order_by(Episode.id)
             .execution_options(populate_existing=True))
    if episode_ids is not None:
        query = query.where(Episode.id.in_(episode_ids))
    sources = []
    for episode in s.scalars(query).all():
        text = (episode.main_text or "").strip()
        digest = summary_source_hash(text)
        if text and (episode.summary is None or episode.summary.source_hash != digest):
            sources.append(EpisodeSummarySource(id=episode.id, title=episode.title or "", start=episode.start,
                                                main_text=text, source_hash=digest))
    return sources


def write_summary(s: Session, episode_id: int, source_hash: str, text: str) -> EpisodeSummary:
    row = s.scalar(select(EpisodeSummary).where(EpisodeSummary.episode_id == episode_id))
    if row is None:
        row = EpisodeSummary(episode_id=episode_id)
        s.add(row)
    row.source_hash = source_hash
    row.text = text
    s.flush()
    return row
