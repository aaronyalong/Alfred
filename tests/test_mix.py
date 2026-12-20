import random
import uuid
from datetime import UTC, datetime, timedelta

from alfred.mix import INTERVALS, Candidate, due, pick

A, B = uuid.uuid4(), uuid.uuid4()
DAY = datetime(2026, 12, 1, tzinfo=UTC)


def question(
    document: uuid.UUID, last_correct: bool | None, days_ago: int = 0, streak: int = 1
) -> Candidate:
    seen = None if last_correct is None else DAY - timedelta(days=days_ago)
    return Candidate(uuid.uuid4(), document, last_correct, seen, streak if last_correct else 0)


def chosen(candidates: list[Candidate], count: int, seed: int = 0) -> list[Candidate]:
    return pick(candidates, count, random.Random(seed), at=DAY)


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


def test_a_right_answer_waits_longer_each_day_it_is_right_again() -> None:
    waits = [question(A, True, streak=n).due_at for n in range(1, len(INTERVALS) + 3)]

    assert [(at - DAY).days for at in waits if at] == [1, 3, 7, 16, 35, 75, 75, 75]
    assert question(A, False).due_at == DAY  # a miss is due at once
    assert question(A, None).due_at is None


def test_due_questions_come_before_new_ones_and_the_rest_wait() -> None:
    overdue = question(A, True, days_ago=10, streak=2)  # due after 3 days
    waiting = question(A, True, days_ago=10, streak=4)  # due after 16
    sooner = question(A, True, days_ago=2, streak=2)  # due tomorrow
    fresh = question(A, None)
    everything = [waiting, sooner, fresh, overdue]

    assert due(everything, DAY) == 1
    assert chosen(everything, 1) == [overdue]
    assert set(chosen(everything, 2)) == {overdue, fresh}
    assert set(chosen(everything, 3)) == {overdue, fresh, sooner}  # the soonest due of the rest
