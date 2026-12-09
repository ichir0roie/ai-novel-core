#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from data_access_logic.character.skills import skills_of
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.material import Material
from data_access_logic.query import common_query
from db.schema import (
    Character, CharacterDay, CharacterHistoryKnower, CharacterMotivation, CharacterNuance, CharacterRelation,
    CharacterRelationKnower, CharacterSkillHistoryKnower, CharacterSpeech, Episode, EventAction, EventCharacter, Expansion,
    IdeaHistoryKnower, LocationHistoryKnower, PlotCharacter, SocialGroupHistoryKnower, SocialGroupMember,
    SocialGroupMemberHistoryKnower, SocialGroupMemberKnower, SocialGroupNormCharacter, SocialGroupTieKnower, SocialGroupView,
)


class DeletedCharacter(Material):
    id: int
    name: str | None = None
    kind: str


class DeleteCharacter(CommitEntrypoint):
    """人物を消す。期間ごとの値・説明の変化・出自と居場所・相関・スキル・モチベーション・話に名前だけ出る行・
    来歴を知る人の行・人物モードの一時間ごとの行動と一日の記録も消す。人物モードで動いた展開は記録として残し、主役だけ空にする。

    出来事の当事者か、話の登場人物・視点になっている人物は止まる(先に出来事・話から外す)。
    """

    def __init__(self, character_id: int):
        self.character_id = character_id

    def execute(self, s: Session) -> DeletedCharacter:
        record = common_query.get_row(s, Character, self.character_id)
        if s.scalars(select(EventCharacter.id).where(EventCharacter.character_id == record.id)).first() is not None:
            raise ValueError(f"character_id={record.id} は出来事の当事者になっている。先に出来事から外す")
        episode_id = s.scalars(select(Episode.id).where(Episode.viewpoint_character_id == record.id)).first()
        if episode_id is not None:
            raise ValueError(f"character_id={record.id} は話 id={episode_id} の視点になっている。先に話から外す")
        plot_id = s.scalars(select(PlotCharacter.plot_id).where(
            PlotCharacter.character_id == record.id, PlotCharacter.mentioned.is_(False))).first()
        if plot_id is not None:
            raise ValueError(f"character_id={record.id} はプロット id={plot_id} の登場人物になっている。先にプロットから外す")

        deleted = DeletedCharacter.model_validate(record)
        # 期間ごとの値・説明の変化・出自と居場所は selectin で読まれ、cascade で消える。それ以外は先に消す
        s.execute(delete(PlotCharacter).where(PlotCharacter.character_id == record.id))
        # 話から外した人物のセリフの行も、話の登場人物の結びとは別に残っている
        s.execute(delete(CharacterSpeech).where(CharacterSpeech.character_id == record.id))
        # 自分の来歴の知る人の行は cascade で消える。ほかの人物の来歴・スキルの来歴・アイデアの履歴の知る人に入った行は先に消す
        for knower_model in (CharacterHistoryKnower, CharacterSkillHistoryKnower, IdeaHistoryKnower, LocationHistoryKnower,
                             CharacterRelationKnower, SocialGroupHistoryKnower, SocialGroupMemberKnower,
                             SocialGroupMemberHistoryKnower, SocialGroupTieKnower):
            s.execute(delete(knower_model).where(knower_model.knower_id == record.id))
        # スキルは人物から辿らない(`Character` にリレーションが無い)ので、来歴・知る相手の行ごと cascade で消えるよう一行ずつ消す
        for skill in skills_of(s, record.id):
            s.delete(skill)
        s.execute(delete(CharacterMotivation).where(CharacterMotivation.character_id == record.id))
        s.execute(delete(CharacterNuance).where(or_(
            CharacterNuance.character_id == record.id, CharacterNuance.target_character_id == record.id)))
        # 関係の来歴・知る相手の行ごと cascade で消えるよう一行ずつ消す
        for relation in s.scalars(select(CharacterRelation).where(or_(
                CharacterRelation.character_1_id == record.id, CharacterRelation.character_2_id == record.id))).all():
            s.delete(relation)
        # 所属は役・知る相手・来歴ごと cascade で消えるよう一行ずつ消す
        for member in s.scalars(select(SocialGroupMember).where(SocialGroupMember.character_id == record.id)).all():
            s.delete(member)
        s.execute(delete(SocialGroupNormCharacter).where(SocialGroupNormCharacter.character_id == record.id))
        s.execute(delete(SocialGroupView).where(SocialGroupView.character_id == record.id))
        s.execute(delete(EventAction).where(EventAction.character_id == record.id))
        s.execute(delete(CharacterDay).where(CharacterDay.character_id == record.id))
        # 展開は世界に足した行の記録なので消さない。取り消しは記録をたどるだけで、主役は使わない
        s.execute(update(Expansion).where(Expansion.actor_id == record.id).values(actor_id=None))
        s.delete(record)
        return deleted
