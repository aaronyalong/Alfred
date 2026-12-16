"""Mixed sets: questions a space already has, picked so that what you got wrong comes back.

A mixed set copies its questions from the space's other sets, the built-in banks and the
sets Claude wrote, so it costs nothing. Each copy keeps `source_id`, the question it was
copied from, and answers to the copy and to the original make one history.

The pick, in order:
1. questions whose latest answer was wrong;
2. questions never answered, taking turns between documents (in drills, a document is a
   topic) so a set spreads out, the weakest document first;
3. questions answered right, the longest ago first.

A skipped question doesn't count as answered.
"""

import random
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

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
)

_QUIZ_TYPES = {"multiple_choice": SetFormat.MULTIPLE_CHOICE, "true_false": SetFormat.TRUE_FALSE}
_LONG_AGO = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Candidate:
    id: uuid.UUID
    document_id: uuid.UUID
    last_correct: bool | None  # the latest answer; None if never answered
    last_seen: datetime | None


def pick(candidates: Sequence[Candidate], count: int, rng: random.Random) -> list[Candidate]:
    """Up to `count` questions in the order above, then shuffled."""
    missed = [c for c in candidates if c.last_correct is False]
    fresh = [c for c in candidates if c.last_correct is None]
    known = sorted(
        (c for c in candidates if c.last_correct), key=lambda c: c.last_seen or _LONG_AGO
    )
    rng.shuffle(missed)
    chosen = missed[:count]
    chosen += _take_turns(fresh, _weakness(candidates), rng)[: count - len(chosen)]
    chosen += known[: count - len(chosen)]
    rng.shuffle(chosen)
    return chosen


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
    # Oldest first, so a later answer replaces an earlier one.
    latest = {question_id: (correct, at) for question_id, correct, at in answers}
    return [
        Candidate(question_id, document_id, *latest.get(question_id, (None, None)))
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
