"""Mixed sets: questions a space already has, picked so that what you got wrong comes back.

A mixed set copies its questions from the space's other sets, the built-in banks and the
sets Claude wrote, so it costs nothing. Each copy keeps `source_id`, the question it was
copied from, and answers to the copy and to the original make one history.

Questions come back on a schedule (spaced repetition): a question answered right waits a
day, then 3 days, then a week, and so on up to INTERVALS' last step, one step further for
each day it is answered right again. A wrong answer sends it back to the start, due at once.
The schedule is worked out from the answers on record, so there is nothing else to store.

The pick, in order:
1. questions that are due: the ones last answered wrong, then the ones answered right
   whose wait is over, the longest overdue first;
2. questions never answered, taking turns between documents (in drills, a document is a
   topic) so a set spreads out, the weakest document first;
3. questions not due yet, the soonest due first.

A skipped question doesn't count as answered.
"""

import random
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from alfred.db.models import (
    Answer,
    Attempt,
    PracticeSet,
    QuestionRecord,
    SetFormat,
    SetOrigin,
    SetStatus,
    Space,
    now,
)

_QUIZ_TYPES = {"multiple_choice": SetFormat.MULTIPLE_CHOICE, "true_false": SetFormat.TRUE_FALSE}
_LONG_AGO = datetime.min.replace(tzinfo=UTC)
# How long a question waits after it was answered right on 1, 2, 3, ... days in a row.
INTERVALS = tuple(timedelta(days=days) for days in (1, 3, 7, 16, 35, 75))


@dataclass(frozen=True)
class Candidate:
    id: uuid.UUID
    document_id: uuid.UUID
    last_correct: bool | None = None  # the latest answer; None if never answered
    last_seen: datetime | None = None
    # Days in a row with a right answer, up to the latest answer. Two right answers on one
    # day count once: answering a question twice in a sitting isn't remembering it twice.
    streak: int = 0

    @property
    def due_at(self) -> datetime | None:
        """When it should come back; None if it was never answered."""
        if self.last_seen is None or self.last_correct is None:
            return None
        if not self.last_correct:
            return self.last_seen
        return self.last_seen + INTERVALS[min(max(self.streak, 1), len(INTERVALS)) - 1]

    def is_due(self, at: datetime) -> bool:
        return self.due_at is not None and self.due_at <= at


def pick(
    candidates: Sequence[Candidate], count: int, rng: random.Random, at: datetime | None = None
) -> list[Candidate]:
    """Up to `count` questions in the order above, then shuffled."""
    at = at or now()
    missed = [c for c in candidates if c.last_correct is False]
    fresh = [c for c in candidates if c.last_correct is None]
    # Due ones and the rest sort the same way: by when they are, or were, due.
    known = sorted((c for c in candidates if c.last_correct), key=lambda c: c.due_at or _LONG_AGO)
    due = [c for c in known if c.is_due(at)]
    rng.shuffle(missed)
    chosen = (missed + due)[:count]
    chosen += _take_turns(fresh, _weakness(candidates), rng)[: count - len(chosen)]
    chosen += known[len(due) :][: count - len(chosen)]
    rng.shuffle(chosen)
    return chosen


def due(candidates: Sequence[Candidate], at: datetime | None = None) -> int:
    """How many are due now: last answered wrong, or answered right long enough ago."""
    at = at or now()
    return sum(c.is_due(at) for c in candidates)


def _weakness(candidates: Sequence[Candidate]) -> dict[uuid.UUID, float]:
    """Per document, the share of its answered questions whose latest answer was wrong."""
    answered: dict[uuid.UUID, list[bool]] = defaultdict(list)
    for c in candidates:
        if c.last_correct is not None:
            answered[c.document_id].append(not c.last_correct)
    return {document: sum(wrong) / len(wrong) for document, wrong in answered.items()}


def _take_turns(
    candidates: list[Candidate], weakness: dict[uuid.UUID, float], rng: random.Random
) -> list[Candidate]:
    groups: dict[uuid.UUID, list[Candidate]] = defaultdict(list)
    for c in candidates:
        groups[c.document_id].append(c)
    for group in groups.values():
        rng.shuffle(group)
    # The weakest first; ties, such as documents not tried yet, in random order.
    order = sorted(groups, key=lambda d: (-weakness.get(d, 0.0), rng.random()))
    turns: list[Candidate] = []
    for n in range(max((len(g) for g in groups.values()), default=0)):
        turns += [groups[d][n] for d in order if n < len(groups[d])]
    return turns


def candidates(session: Session, space_id: uuid.UUID) -> list[Candidate]:
    """The space's quiz questions that can go in a mix, each with its latest answer."""
    rows = session.execute(
        select(QuestionRecord.id, QuestionRecord.document_id, QuestionRecord.data)
        .join(PracticeSet)
        .where(
            PracticeSet.space_id == space_id,
            PracticeSet.status == SetStatus.READY,
            PracticeSet.origin != SetOrigin.MIX,
            QuestionRecord.source_id.is_(None),
            QuestionRecord.problems.is_(None),
            QuestionRecord.flagged_at.is_(None),
        )
    )
    original = func.coalesce(QuestionRecord.source_id, QuestionRecord.id)
    answers = session.execute(
        select(original, Answer.correct, Attempt.created_at)
        .select_from(QuestionRecord)
        .join(Answer, Answer.question_id == QuestionRecord.id)
        .join(Attempt, Attempt.id == Answer.attempt_id)
        .join(PracticeSet, PracticeSet.id == QuestionRecord.set_id)
        .where(PracticeSet.space_id == space_id, Answer.given.is_not(None))
        .order_by(Attempt.created_at)
    )
    # Oldest first, so a later answer replaces an earlier one and a streak builds in order.
    latest: dict[uuid.UUID, tuple[bool, datetime, int, date | None]] = {}
    for question_id, correct, at in answers:
        _, _, streak, right_on = latest.get(question_id, (None, None, 0, None))
        if not correct:
            latest[question_id] = (False, at, 0, None)
        elif right_on == at.date():
            latest[question_id] = (True, at, streak, right_on)
        else:
            latest[question_id] = (True, at, streak + 1, at.date())
    return [
        Candidate(question_id, document_id, *latest.get(question_id, (None, None, 0, None))[:3])
        for question_id, document_id, data in rows
        if data.get("type") in _QUIZ_TYPES
    ]


def make_mix(
    session: Session, space: Space, count: int, rng: random.Random | None = None
) -> PracticeSet | None:
    """A new mixed set of up to `count` questions, or None if the space has none to mix."""
    chosen = pick(candidates(session, space.id), count, rng or random.Random())
    if not chosen:
        return None
    originals = {
        q.id: q
        for q in session.scalars(
            select(QuestionRecord).where(QuestionRecord.id.in_([c.id for c in chosen]))
        )
    }
    copies = [
        QuestionRecord(
            document_id=originals[c.id].document_id,
            position=n,
            data=originals[c.id].data,
            problems=None,
            source_id=c.id,
        )
        for n, c in enumerate(chosen)
    ]
    used = {c.document_id for c in chosen}
    kinds = {_QUIZ_TYPES[q.data["type"]] for q in copies}
    mixes = sum(s.origin is SetOrigin.MIX for s in space.sets)
    record = PracticeSet(
        space=space,
        name=f"Mixed set {mixes + 1}",
        status=SetStatus.READY,
        count=len(copies),
        format=kinds.pop() if len(kinds) == 1 else SetFormat.MIXED,
        origin=SetOrigin.MIX,
        cost_usd=0.0,
        documents=[d for d in space.documents if d.id in used],
        questions=copies,
    )
    session.add(record)
    session.flush()
    return record
