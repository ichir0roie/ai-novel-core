"""人物の体の跡と装いを由来から決める(`data_access_logic/character/looks.py`)。"""
import random

from data_access_logic import constants
from data_access_logic.character.generator_models import HistoryItemDraft
from data_access_logic.character.looks import (
    ChosenMark, DrawnMark, Looks, LooksMaterial, MarkOriginCandidates, MarkOriginDraft, OutfitCandidates, OutfitDraft,
    WornItemDraft, drawn_marks, looks, mark_origin, outfit,
)
from db.stamp import Stamp

_LOST = {part for part, _, _ in constants.LOST_PARTS}
_PARTS = {part for part, _, _ in constants.MARK_PARTS}


def _material(age: int = 30) -> LooksMaterial:
    return LooksMaterial(time=Stamp.parse("1593/04/01"), age=age, sex="女", text="港の荷役頭",
                         history=[HistoryItemDraft(age=19, text="北の砦の籠城で槍兵として戦った")])


def _bare(part: str) -> str:
    return part.removeprefix("左の").removeprefix("右の")


class _LooksAI:
    def __init__(self, causes: list[str], ages: list[int] | None = None, sources: list[str] | None = None):
        self.causes = causes
        self.ages = ages or [10] * len(causes)
        self.sources = sources or list(constants.OUTFIT_SOURCES[:3])
        self.prompts: list[tuple[type, str]] = []

    def generate(self, prompt, output, system=None, timeout=None, model=None, effort=None, style_scope=None):
        self.prompts.append((output, prompt))
        if output is MarkOriginCandidates:
            return MarkOriginCandidates(candidates=[
                MarkOriginDraft(cause=cause, age=age, event=f"{cause}の出来事", look=f"{cause}の跡")
                for cause, age in zip(self.causes, self.ages)])
        return OutfitCandidates(candidates=[
            OutfitDraft(source=source, items=[WornItemDraft(name=f"{source}の外套", look="灰色の外套", origin=f"{source}から")])
            for source in self.sources])


def test_drawn_marks_vary_in_part_and_kind():
    drawn = [mark for seed in range(300) for mark in drawn_marks(random.Random(seed))]

    # 部位はサイコロで散り、同じ形の跡でも一つの部位に寄らない
    assert len({_bare(mark.part) for mark in drawn if mark.kind == "傷跡"}) >= 10
    assert {mark.kind for mark in drawn} == set(constants.MARK_KIND_WEIGHTS)
    for mark in drawn:
        assert _bare(mark.part) in (_LOST if mark.kind == "欠損" else _PARTS)
    counts = {len(drawn_marks(random.Random(seed))) for seed in range(300)}
    assert counts == set(constants.MARK_COUNT_WEIGHTS)


def test_drawn_marks_never_repeat_a_part():
    for seed in range(300):
        parts = [_bare(mark.part) for mark in drawn_marks(random.Random(seed))]
        assert len(parts) == len(set(parts))


def test_mark_origin_branches_by_cause():
    causes = list(constants.MARK_CAUSES[:constants.MARK_ORIGIN_CANDIDATE_COUNT])
    mark = DrawnMark(kind="傷跡", part="左の頬", covered=False)
    picked = {chosen.origin.cause for seed in range(200)
              if (chosen := mark_origin(_LooksAI(causes), random.Random(seed), _material(), mark)) is not None}

    # 同じ部位・同じ形の跡が、由来の種類の数だけ分かれる
    assert len(picked) >= 10


def test_mark_origin_drops_repeated_unknown_and_later_causes():
    ai = _LooksAI(["戦場", "戦場", "空から降ってきた", "病・毒"], ages=[19, 19, 5, 40])
    mark = DrawnMark(kind="欠損", part="右の指一本", covered=False)
    picked = {chosen.origin.cause for seed in range(50)
              if (chosen := mark_origin(ai, random.Random(seed), _material(age=30), mark)) is not None}

    # 一覧に無い種類と、今の歳より後の跡は選ばない。同じ種類は一つに数える
    assert picked == {"戦場"}
    request = ai.prompts[0][1]
    assert "右の指一本" in request and "北の砦の籠城" in request and "刑罰・拷問・私刑" in request


def test_mark_origin_without_candidates():
    assert mark_origin(_LooksAI([]), random.Random(0), _material(), DrawnMark(kind="傷跡", part="額", covered=False)) is None


def test_outfit_branches_by_source_and_sees_marks():
    sources = list(constants.OUTFIT_SOURCES[:constants.OUTFIT_CANDIDATE_COUNT])
    mark = ChosenMark(drawn=DrawnMark(kind="欠損", part="左の片目", covered=False),
                      origin=MarkOriginDraft(cause="獣・狩り", age=12, event="狼に", look="左目は閉じたまま"))
    ai = _LooksAI([], sources=sources)
    picked = set()
    for seed in range(200):
        drawn = outfit(ai, random.Random(seed), _material(), [mark])
        assert drawn is not None
        picked.add(drawn.source)
    assert len(picked) >= 10
    assert "左目は閉じたまま" in ai.prompts[0][1]


def test_looks_wears_visible_marks_and_keeps_covered_ones_in_history():
    chosen = Looks(marks=[
        ChosenMark(drawn=DrawnMark(kind="傷跡", part="額", covered=False),
                   origin=MarkOriginDraft(cause="転落・落馬・崩落", age=8, event="石垣から落ちた。", look="額に白い筋")),
        ChosenMark(drawn=DrawnMark(kind="傷跡", part="背", covered=True),
                   origin=MarkOriginDraft(cause="刑罰・拷問・私刑", age=20, event="鞭打たれた。", look="背に鞭の跡")),
    ], outfit=OutfitDraft(source="形見・贈り物", items=[
        WornItemDraft(name="母の帯", look="色の褪せた藍の帯", origin="亡くした母の形見"),
        WornItemDraft(name="", look="名の無い物", origin="捨てる"),
    ]))

    # 見える跡と身に着けている物は装いの物に、服に隠れる跡は来歴に見え方ごと置く
    assert [(thing.name, thing.look, thing.origin, thing.age) for thing in chosen.worn()] == [
        ("額の傷跡", "額に白い筋", "石垣から落ちた。", 8), ("母の帯", "色の褪せた藍の帯", "亡くした母の形見", None)]
    assert [(item.age, item.text) for item in chosen.history()] == [(8, "石垣から落ちた。"), (20, "鞭打たれた。背に鞭の跡")]


def test_looks_runs_marks_then_outfit():
    ai = _LooksAI(["戦場", "決闘・喧嘩"])
    for seed in range(30):
        ai.prompts.clear()
        chosen = looks(ai, random.Random(seed), _material())
        assert [output for output, _ in ai.prompts] == [MarkOriginCandidates] * len(chosen.marks) + [OutfitCandidates]
        assert chosen.outfit is not None
