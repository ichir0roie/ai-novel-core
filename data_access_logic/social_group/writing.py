#!/usr/bin/env python3
"""群れ・所属・ルール・線の子の行を書く。足す入口と直す入口の両方から呼ぶ(直す入口は渡した配列だけを置き換える)。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.social_group.checks import check_bindings, check_parents, check_span, check_territory
from data_access_logic.social_group.form import (
    SocialGroupCreateForm, SocialGroupMemberCreateForm, SocialGroupMemberUpdateForm, SocialGroupNormCreateForm,
    SocialGroupNormUpdateForm, SocialGroupTieCreateForm, SocialGroupTieUpdateForm, SocialGroupUpdateForm,
)
from db.child_lists import replaced_histories, replaced_knowers, replaced_rows
from db.schema import (
    Character, Location, SocialGroup, SocialGroupHistory, SocialGroupMember, SocialGroupMemberHistory,
    SocialGroupMemberKnower, SocialGroupMemberTerm, SocialGroupNorm, SocialGroupNormCharacter, SocialGroupParent,
    SocialGroupTie, SocialGroupTieKnower,
)


def write_group(s: Session, record: SocialGroup, form: SocialGroupCreateForm | SocialGroupUpdateForm) -> None:
    for key in ("territory_location_id", "known_location_id", "base_location_id"):
        CommitEntrypoint.check_exists(s, Location, getattr(form, key), key)
    for row in form.parents or []:
        CommitEntrypoint.check_exists(s, SocialGroup, row.parent_social_group_id, "parent_social_group_id")
    if form.parents is not None:
        record.parents = replaced_rows(record.parents, form.parents, SocialGroupParent)
    if form.histories is not None:
        for row in form.histories:
            for knower in row.knowers or []:
                CommitEntrypoint.check_exists(s, Character, knower.knower_id, "knower_id")
        record.histories = replaced_histories(record.histories, form.histories, SocialGroupHistory)
    check_span(record, "social_group")
    check_parents(s, record)
    check_territory(s, record)


def write_member(s: Session, record: SocialGroupMember,
                 form: SocialGroupMemberCreateForm | SocialGroupMemberUpdateForm) -> None:
    CommitEntrypoint.check_exists(s, SocialGroup, form.social_group_id, "social_group_id")
    CommitEntrypoint.check_exists(s, Character, form.character_id, "character_id")
    for knower in [*(form.knowers or []), *(knower for row in form.histories or [] for knower in row.knowers or [])]:
        CommitEntrypoint.check_exists(s, Character, knower.knower_id, "knower_id")
    if form.terms is not None:
        record.terms = replaced_rows(record.terms, form.terms, SocialGroupMemberTerm)
    if form.knowers is not None:
        record.knowers = replaced_knowers(record.knowers, form.knowers, SocialGroupMemberKnower)
    if form.histories is not None:
        # 新しい来歴の行は、所属の本人だけが知る(人物の来歴と同じ既定)
        owner = s.get_one(Character, record.character_id)
        record.histories = replaced_histories(record.histories, form.histories, SocialGroupMemberHistory, owner)
    check_span(record, "social_group_member")
    for term in record.terms:
        check_span(term, "terms")


def write_norm(s: Session, record: SocialGroupNorm, form: SocialGroupNormCreateForm | SocialGroupNormUpdateForm) -> None:
    CommitEntrypoint.check_exists(s, SocialGroup, form.social_group_id, "social_group_id")
    for row in form.characters or []:
        CommitEntrypoint.check_exists(s, Character, row.character_id, "character_id")
    if form.characters is not None:
        record.characters = replaced_rows(record.characters, form.characters, SocialGroupNormCharacter)
    check_span(record, "social_group_norm")
    check_bindings(record.characters)


def write_tie(s: Session, record: SocialGroupTie, form: SocialGroupTieCreateForm | SocialGroupTieUpdateForm) -> None:
    CommitEntrypoint.check_exists(s, SocialGroup, form.social_group_1_id, "social_group_1_id")
    CommitEntrypoint.check_exists(s, SocialGroup, form.social_group_2_id, "social_group_2_id")
    for knower in form.knowers or []:
        CommitEntrypoint.check_exists(s, Character, knower.knower_id, "knower_id")
    if form.knowers is not None:
        record.knowers = replaced_knowers(record.knowers, form.knowers, SocialGroupTieKnower)
    if record.social_group_1_id == record.social_group_2_id:
        raise ValueError("social_group_1_id と social_group_2_id は別の群れ")
    check_span(record, "social_group_tie")
