"""人物の体の跡と装いを由来から決める(`data_access_logic/character/looks.py`)。"""
import random

from data_access_logic import constants
from data_access_logic.character.generator_models import HistoryItemDraft
from data_access_logic.character.looks import (
    ChosenMark, Looks, LooksMaterial, MarkFeatureCandidates, MarkFeatureDraft, MarkOriginCandidates, MarkOriginDraft,
    OutfitCandidates, OutfitDraft, WornItemDraft, looks, mark_feature, mark_origins, marks, outfit,
)
from db.stamp import Stamp


def _material(age: int = 30) -> LooksMaterial:
    return LooksMaterial(time=Stamp.parse("1593/04/01"), age=age, sex="女", text="港の荷役頭",
                         history=[HistoryItemDraft(age=19, text="北の砦の籠城で槍兵として戦った")])


def _origin(cause: str, age: int = 10, leaves_mark: bool = True) -> MarkOriginDraft:
    return MarkOriginDraft(cause=cause, age=age, event=f"{cause}の出来事", leaves_mark=leaves_mark)


class _LooksAI:
    def __init__(self, origins: list[MarkOriginDraft] | None = None, parts: list[str] | None = None,
                 sources: list[str] | None = None):
        self.origins = origins if origins is not None else [_origin("戦場", 19), _origin("病・毒", 25)]
        self.parts = parts or ["左の頬", "右の前腕", "背"]
        self.sources = sources or list(constants.OUTFIT_SOURCES[:3])
        self.prompts: list[tuple[type, str]] = []

    def generate(self, prompt, output, system=None, timeout=None, model=None, effort=None, style_scope=None):
        self.prompts.append((output, prompt))
        if output is MarkOriginCandidates:
            return MarkOriginCandidates(candidates=self.origins)
        if output is MarkFeatureCandidates:
            return MarkFeatureCandidates(candidates=[
                MarkFeatureDraft(kind="傷跡", part=part, covered=part == "背", look=f"{part}の跡") for part in self.parts])
        return OutfitCandidates(candidates=[
            OutfitDraft(source=source, items=[WornItemDraft(name=f"{source}の外套", look="灰色の外套", origin=f"{source}から")])
            for source in self.sources])


def test_mark_origins_draws_from_origins_that_leave_marks():
    ai = _LooksAI([_origin("戦場", 19), _origin("戦場", 19), _origin("病・毒", 25, leaves_mark=False),
                   _origin("決闘・喧嘩", 40), _origin("空から降ってきた", 5), _origin("獣・狩り", 12)])
    picked = set()
    for seed in range(50):
        drawn = mark_origins(ai, random.Random(seed), _material(age=30), 2)
        assert len(drawn) == 2 and len({origin.cause for origin in drawn}) == 2
        picked.update(origin.cause for origin in drawn)

    # 跡の残らない由来・一覧に無い種類・今の歳より後の出来事は選ばない。同じ出来事は一つに数える
    assert picked == {"戦場", "獣・狩り"}
    assert "北の砦の籠城" in ai.prompts[0][1] and "刑罰・拷問・私刑" in ai.prompts[0][1]


def test_mark_origins_skips_when_nothing_leaves_a_mark():
    ai = _LooksAI([_origin("病・毒", leaves_mark=False), _origin("水・寒さ", leaves_mark=False)])
    assert mark_origins(ai, random.Random(0), _material(), 2) == []


def test_mark_feature_branches_by_part_from_the_origin():
    parts = [f"部位{number}" for number in range(constants.MARK_FEATURE_CANDIDATE_COUNT)]
    ai = _LooksAI(parts=parts)
    picked = {feature.part for seed in range(200)
              if (feature := mark_feature(ai, random.Random(seed), _material(), _origin("戦場", 19), [])) is not None}

    # 同じ由来でも、どこにどう残るかがサイコロで分かれる
    assert len(picked) >= 10
    assert "戦場の出来事" in ai.prompts[0][1]


def test_mark_feature_avoids_taken_parts():
    ai = _LooksAI(parts=["左の頬", "右の前腕"])
    for seed in range(20):
        feature = mark_feature(ai, random.Random(seed), _material(), _origin("戦場", 19), ["左の頬"])
        assert feature is not None and feature.part == "右の前腕"


def test_marks_follow_the_drawn_count():
    for seed in range(100):
        ai = _LooksAI()
        drawn = marks(ai, random.Random(seed), _material())
        calls = [output for output, _ in ai.prompts]
        if not drawn:
            # 数が 0 なら AI を呼ばない
            assert calls == []
        else:
            assert calls == [MarkOriginCandidates] + [MarkFeatureCandidates] * len(drawn)
            assert len({mark.feature.part for mark in drawn}) == len(drawn)


def test_outfit_branches_by_source_and_sees_marks():
    sources = list(constants.OUTFIT_SOURCES[:constants.OUTFIT_CANDIDATE_COUNT])
    mark = ChosenMark(origin=_origin("獣・狩り", 12),
                      feature=MarkFeatureDraft(kind="欠損", part="左目", covered=False, look="左目は閉じたまま"))
    ai = _LooksAI(sources=sources)
    picked = set()
    for seed in range(200):
        drawn = outfit(ai, random.Random(seed), _material(), [mark])
        assert drawn is not None
        picked.add(drawn.source)
    assert len(picked) >= 10
    assert "左目は閉じたまま" in ai.prompts[0][1]


def test_looks_wears_visible_marks_and_keeps_covered_ones_in_history():
    chosen = Looks(marks=[
        ChosenMark(origin=MarkOriginDraft(cause="転落・落馬・崩落", age=8, event="石垣から落ちた。", leaves_mark=True),
                   feature=MarkFeatureDraft(kind="傷跡", part="額", covered=False, look="額に白い筋")),
        ChosenMark(origin=MarkOriginDraft(cause="刑罰・拷問・私刑", age=20, event="鞭打たれた。", leaves_mark=True),
                   feature=MarkFeatureDraft(kind="傷跡", part="背", covered=True, look="背に鞭の跡")),
    ], outfit=OutfitDraft(source="形見・贈り物", items=[
        WornItemDraft(name="母の帯", look="色の褪せた藍の帯", origin="亡くした母の形見"),
        WornItemDraft(name="", look="名の無い物", origin="捨てる"),
    ]))

    # 見える跡と身に着けている物は装いの物に置き、どの跡も来歴にどこにどう残ったかを添える
    assert [(thing.name, thing.look, thing.origin, thing.age) for thing in chosen.worn()] == [
        ("額の傷跡", "額に白い筋", "石垣から落ちた。", 8), ("母の帯", "色の褪せた藍の帯", "亡くした母の形見", None)]
    assert [(item.age, item.text) for item in chosen.history()] == [(8, "石垣から落ちた。額に白い筋"), (20, "鞭打たれた。背に鞭の跡")]


def test_looks_runs_marks_then_outfit():
    for seed in range(30):
        ai = _LooksAI()
        chosen = looks(ai, random.Random(seed), _material())
        assert [output for output, _ in ai.prompts][-1] is OutfitCandidates
        assert chosen.outfit is not None
