import random
import uuid
from datetime import UTC, datetime, timedelta

from alfred.mix import Candidate, pick

A, B = uuid.uuid4(), uuid.uuid4()
DAY = datetime(2026, 12, 1, tzinfo=UTC)


def question(document: uuid.UUID, last_correct: bool | None, days_ago: int = 0) -> Candidate:
    seen = None if last_correct is None else DAY - timedelta(days=days_ago)
    return Candidate(uuid.uuid4(), document, last_correct, seen)


def chosen(candidates: list[Candidate], count: int, seed: int = 0) -> list[Candidate]:
    return pick(candidates, count, random.Random(seed))


def test_questions_answered_wrong_come_first_then_new_ones() -> None:
    missed = [question(A, False) for _ in range(3)]
    fresh = [question(A, None) for _ in range(5)]
    known = [question(A, True) for _ in range(5)]

    picked = chosen(known + fresh + missed, 4)

    assert set(missed) < set(picked)
    assert len([c for c in picked if c in fresh]) == 1


def test_new_questions_take_turns_between_documents() -> None:
    fresh = [question(d, None) for d in (A, B) for _ in range(5)]

    for seed in range(20):
        picked = chosen(fresh, 4, seed)
        assert sorted(c.document_id == A for c in picked) == [False, False, True, True]


def test_the_weakest_document_gets_the_first_turn() -> None:
    weak_miss = question(B, False)
    candidates = [
        question(A, True),
        question(A, None),
        question(B, True),
        weak_miss,
        question(B, None),
    ]

    for seed in range(20):
        picked = chosen(candidates, 2, seed)
        assert weak_miss in picked
        assert {c.document_id for c in picked} == {B}


def test_questions_answered_right_come_back_the_longest_ago_first() -> None:
    recent, old = question(A, True, days_ago=1), question(A, True, days_ago=30)

    assert chosen([recent, old], 1) == [old]


def test_a_small_space_gives_what_it_has() -> None:
    candidates = [question(A, None), question(B, False)]

    assert set(chosen(candidates, 10)) == set(candidates)
    assert chosen([], 10) == []
