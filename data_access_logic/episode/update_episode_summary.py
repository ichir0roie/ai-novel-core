#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode.summary import EpisodeSummaryText, write_summary
from data_access_logic.query import common_query
from db.schema import Episode, summary_source_hash


class UpdateEpisodeSummary(CommitEntrypoint):
    """話の要約を、確定した本文と突き合わせて直した文に置き換える(全文を渡す)。

    要約は AI が作るので、本文との食い違いや、ほかの人物が知るはずのないことが残ることがある。
    本文を直すと、次の `SummarizeEpisodes` で作り直される。"""

    def __init__(self, episode_id: int, text: str):
        self.episode_id = episode_id
        self.text = text

    def execute(self, s: Session) -> EpisodeSummaryText:
        episode = common_query.get_row(s, Episode, self.episode_id)
        body = (episode.main_text or "").strip()
        if not body or not self.text.strip():
            raise ValueError(f"話 id={episode.id} の本文か、渡した要約が空")
        row = write_summary(s, episode.id, summary_source_hash(body), self.text.strip())
        return EpisodeSummaryText.model_validate(row)
