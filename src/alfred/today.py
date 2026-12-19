"""Today: a short interview-prep plan, worked out from what has been practised so far.

Rules, not a model call, so the page is free and instant. At most one step of each kind:
1. Questions: a mixed set in the track with the most missed questions; else in a track that
   is under way; else the first topic of a track not started; else a refresher.
2. Coding: the problem last tried and not solved; else a solved one that is due again (a
   week after it was first solved, then a month after each later time); else the next one
   never tried.
3. A mock interview: one started in the last week and not finished; else a new one, if none
   was started in the last week.
4. "About you": a round under way; else one not started; else the round with the most
   answers that could be stronger.

Each step also says whether that kind of practice was already done today.

For the home page, the same history also gives the weakest topics, what was done on each of
the last days, and the streak: how many days in a row had any practice.
"""

import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from alfred import mix
from alfred.coding import CodingProblem
from alfred.db.models import (
    Attempt,
    CodeSubmission,
    CodingProblemRecord,
    FeedbackStatus,
    MockStatus,
    MockTurn,
    Outcome,
    PracticeSet,
    QuestionRecord,
    ResponseRecord,
    SetFormat,
    SetOrigin,
    SetStatus,
    Space,
    SpaceKind,
    now,
)
from alfred.mock import Problem, Role, Stage
from alfred.questions import Feedback, Rating

MOCK_EVERY = timedelta(days=7)
# A solved coding problem comes back this long after the first day it was solved, then this
# long after each later one. Not spaced repetition proper (Phase 6), but it stops a solved
# problem from being gone for good.
SOLVE_AGAIN_AFTER = (timedelta(days=7), timedelta(days=30))
ACTIVITY_DAYS = 105  # 15 weeks, shown as a grid
WEAK_SPOTS = 4


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class StepKind(StrEnum):
    MIX = "mix"  # a new mixed set across a track's topics
    TOPIC = "topic"  # a topic's question bank
    CODING = "coding"
    MOCK = "mock"  # a new mock interview
    CONTINUE_MOCK = "continue_mock"
    ROUND = "round"  # an "About you" interview round


class Step(_Frozen):
    kind: StepKind
    title: str
    reason: str  # why this, from the history
    space_id: uuid.UUID
    target_id: uuid.UUID | None = None  # the set, coding problem or interview to open
    problem_id: str | None = None  # mock: the problem to start
    preview: str | None = None  # coding: the function to write, as its first line
    uses_credit: bool = False  # a model call, so API credit
    done_today: bool = False  # this kind of practice was already done today


class TopicStrength(_Frozen):
    """How a topic's questions stand, by the latest answer to each."""

    document_id: uuid.UUID
    questions: int
    answered: int
    right: int


class TrackProgress(_Frozen):
    id: uuid.UUID
    name: str
    topics: int
    questions: int
    answered: int
    right: int
    coding: int
    coding_solved: int
    mock_problems: int
    mocks_done: int


class WeakSpot(_Frozen):
    """A topic whose latest answers include wrong ones."""

    space_id: uuid.UUID
    track: str
    topic: str
    answered: int
    right: int


class Today(_Frozen):
    steps: list[Step]
    tracks: list[TrackProgress]
    weak_spots: list[WeakSpot]  # the weakest first
    # Things done on each of the last ACTIVITY_DAYS days, oldest first; the last is today.
    activity: list[int]
    streak: int  # days in a row with any practice, up to ACTIVITY_DAYS


def strengths(session: Session, space: Space) -> list[TopicStrength]:
    """Per document of the space, in order. Mixed sets count toward the questions they copy."""
    return _strengths(space, mix.candidates(session, space.id))


def _strengths(space: Space, candidates: list[mix.Candidate]) -> list[TopicStrength]:
    by_document: dict[uuid.UUID, list[mix.Candidate]] = defaultdict(list)
    for candidate in candidates:
        by_document[candidate.document_id].append(candidate)
    return [
        TopicStrength(
            document_id=document.id,
            questions=len(found := by_document.get(document.id, [])),
            answered=sum(c.last_correct is not None for c in found),
            right=sum(c.last_correct is True for c in found),
        )
        for document in space.documents
    ]


def today(session: Session, since: datetime, at: datetime | None = None) -> Today:
    """The plan and each track's progress. `since` is when the user's day began."""
    at = at or now()
    tracks = list(
        session.scalars(
            select(Space).where(Space.kind == SpaceKind.DRILLS).order_by(Space.created_at)
        )
    )
    quiz = {track.id: mix.candidates(session, track.id) for track in tracks}
    found = [
        _quiz_step(tracks, quiz),
        _coding_step(tracks, at),
        _mock_step(tracks, at),
        _round_step(session),
    ]
    done = _done(session, since)
    steps = [s.model_copy(update={"done_today": done[_GROUP[s.kind]]}) for s in found if s]
    activity = _activity(session, since)
    return Today(
        steps=steps,
        tracks=[_progress(t, quiz[t.id]) for t in tracks],
        weak_spots=_weak_spots(tracks, quiz),
        activity=activity,
        streak=_streak(activity),
    )


def _weak_spots(tracks: list[Space], quiz: dict[uuid.UUID, list[mix.Candidate]]) -> list[WeakSpot]:
    """Topics with missed questions: the lowest share right first, then the most missed."""
    spots = [
        WeakSpot(
            space_id=track.id,
            track=track.name,
            topic=document.name,
            answered=strength.answered,
            right=strength.right,
        )
        for track in tracks
        for document, strength in zip(
            track.documents, _strengths(track, quiz[track.id]), strict=True
        )
        if strength.right < strength.answered
    ]
    spots.sort(key=lambda s: (s.right / s.answered, s.right - s.answered))
    return spots[:WEAK_SPOTS]


def _activity(session: Session, since: datetime) -> list[int]:
    """How much was practised on each of the last days, counted from when today began: quiz
    sets handed in, code submitted, and answers in mock interviews and rounds."""
    start = since - timedelta(days=ACTIVITY_DAYS - 1)
    times = [
        Attempt.created_at,
        CodeSubmission.created_at,
        MockTurn.created_at,
        ResponseRecord.created_at,
    ]
    days = [0] * ACTIVITY_DAYS
    for column in times:
        query = select(column).where(column >= start)
        if column is MockTurn.created_at:
            query = query.where(MockTurn.role == Role.CANDIDATE)
        for at in session.scalars(query):
            days[min((at - start) // timedelta(days=1), ACTIVITY_DAYS - 1)] += 1
    return days


def _streak(activity: list[int]) -> int:
    """Days in a row with practice, ending today, or yesterday if today has none yet."""
    days = activity if activity[-1] else activity[:-1]
    streak = 0
    for count in reversed(days):
        if not count:
            break
        streak += 1
    return streak


def _progress(track: Space, candidates: list[mix.Candidate]) -> TrackProgress:
    coding = track.coding_problems
    return TrackProgress(
        id=track.id,
        name=track.name,
        topics=len(track.documents),
        questions=len(candidates),
        answered=sum(c.last_correct is not None for c in candidates),
        right=sum(c.last_correct is True for c in candidates),
        coding=len(coding),
        coding_solved=sum(_solved(p) for p in coding),
        mock_problems=len(track.problems or []),
        mocks_done=sum(m.status is MockStatus.DONE for m in track.mock_interviews),
    )


# --- Questions --------------------------------------------------------------------------------


def _quiz_step(tracks: list[Space], quiz: dict[uuid.UUID, list[mix.Candidate]]) -> Step | None:
    stats = [
        (
            track,
            sum(c.last_correct is False for c in quiz[track.id]),  # missed
            sum(c.last_correct is not None for c in quiz[track.id]),  # answered
            len(quiz[track.id]),
        )
        for track in tracks
        if quiz[track.id]
    ]
    if not stats:
        return None

    track, missed, _, _ = max(stats, key=lambda s: s[1])
    if missed:
        return Step(
            kind=StepKind.MIX,
            title=f"A mixed set in {track.name}",
            reason=f"{_count(missed, 'question')} you missed last time "
            f"{'comes' if missed == 1 else 'come'} back first.",
            space_id=track.id,
        )

    under_way = [s for s in stats if 0 < s[2] < s[3]]
    if under_way:
        track, _, answered, total = min(under_way, key=lambda s: s[2] / s[3])
        return Step(
            kind=StepKind.MIX,
            title=f"A mixed set in {track.name}",
            reason=f"You've answered {answered} of {total} questions here. "
            "New ones next, a few from each topic.",
            space_id=track.id,
        )

    for track, _, answered, _ in stats:
        bank = _first_bank(track) if answered == 0 else None
        if bank:
            return Step(
                kind=StepKind.TOPIC,
                title=f"Start {track.name}: {bank.name}",
                reason=f"{_count(bank.count, 'question')} from the bank. "
                "Read the notes first if the topic is new.",
                space_id=track.id,
                target_id=bank.id,
            )

    # Everything answered, and right: bring back what was seen longest ago.
    def oldest(stat: tuple[Space, int, int, int]) -> datetime:
        return min(c.last_seen for c in quiz[stat[0].id] if c.last_seen)

    track = min(stats, key=oldest)[0]
    return Step(
        kind=StepKind.MIX,
        title=f"A refresher in {track.name}",
        reason="Your latest answer to every question is right. "
        "This brings back the ones you saw longest ago.",
        space_id=track.id,
    )


def _first_bank(track: Space) -> PracticeSet | None:
    """The bank of the track's first topic that has one."""
    banks = {
        s.documents[0].id: s
        for s in track.sets
        if s.origin is SetOrigin.BANK and s.status is SetStatus.READY and s.documents
    }
    return next((banks[d.id] for d in track.documents if d.id in banks), None)


# --- Coding -----------------------------------------------------------------------------------


def _solved(record: CodingProblemRecord) -> bool:
    return any(s.outcome is Outcome.PASSED for s in record.submissions)


def due_again(record: CodingProblemRecord, at: datetime | None = None) -> bool:
    """A solved problem that has waited long enough to be worth solving again."""
    passes = [s.created_at for s in record.submissions if s.outcome is Outcome.PASSED]
    if not passes:
        return False
    days = len({solved.date() for solved in passes})
    wait = SOLVE_AGAIN_AFTER[min(days, len(SOLVE_AGAIN_AFTER)) - 1]
    return (at or now()) - passes[-1] >= wait


def _coding_step(tracks: list[Space], at: datetime) -> Step | None:
    problems = [p for track in tracks for p in track.coding_problems]
    open_ones = [p for p in problems if not _solved(p)]
    tried = [p for p in open_ones if p.submissions]
    due = [p for p in problems if due_again(p, at)]
    solved = len(problems) - len(open_ones)
    if tried:
        record = max(tried, key=lambda p: p.submissions[-1].created_at)
        why = "You tried it and haven't solved it yet."
    elif due:
        # The one left longest. Its last submission passed, or it wouldn't be due.
        record = min(due, key=lambda p: p.submissions[-1].created_at)
        days = (at - record.submissions[-1].created_at).days
        why = f"You solved it {days} days ago. Solve it again from the starter code."
    elif open_ones:
        record = open_ones[0]
        why = f"{solved} of {len(problems)} solved so far."
    else:
        return None
    problem = CodingProblem.model_validate(record.data)
    return Step(
        kind=StepKind.CODING,
        title=problem.title,
        reason=f"{problem.pattern.label}, {problem.difficulty.value}. {why}",
        space_id=record.space_id,
        target_id=record.id,
        preview=next(
            (line for line in problem.starter.splitlines() if line.startswith("def ")), None
        ),
    )


# --- Mock interviews ----------------------------------------------------------------------------


def _mock_step(tracks: list[Space], at: datetime) -> Step | None:
    interviews = [m for track in tracks for m in track.mock_interviews]
    # An unfinished interview older than that was abandoned: it isn't brought up forever.
    under_way = [
        m for m in interviews if m.status is not MockStatus.DONE and at - m.created_at < MOCK_EVERY
    ]
    if under_way:
        interview = max(under_way, key=lambda m: m.created_at)
        stage = list(Stage).index(interview.stage) + 1
        return Step(
            kind=StepKind.CONTINUE_MOCK,
            title=f"Finish your mock interview: {Problem.model_validate(interview.problem).title}",
            reason=f"You're at {interview.stage.label.lower()}, stage {stage} of {len(Stage)}.",
            space_id=interview.space_id,
            target_id=interview.id,
            uses_credit=True,
        )

    last = max((m.created_at for m in interviews), default=None)
    if last and at - last < MOCK_EVERY:
        return None
    with_problems = [t for t in tracks if t.problems]
    if not with_problems:
        return None
    # The track practised least, then its problem taken least; file order breaks ties.
    track = min(with_problems, key=lambda t: len(t.mock_interviews))
    taken = [Problem.model_validate(m.problem).id for m in track.mock_interviews]
    problem = min(
        (Problem.model_validate(p) for p in track.problems or []), key=lambda p: taken.count(p.id)
    )
    days = (at - last).days if last else 0
    return Step(
        kind=StepKind.MOCK,
        title=f"A mock interview: {problem.title}",
        reason=f"Your last one was {days} days ago." if last else "You haven't taken one yet.",
        space_id=track.id,
        problem_id=problem.id,
        uses_credit=True,
    )


# --- About you ----------------------------------------------------------------------------------


def _round_step(session: Session) -> Step | None:
    rounds = list(
        session.scalars(
            select(PracticeSet)
            .join(Space)
            .where(
                Space.kind == SpaceKind.PERSONAL,
                PracticeSet.format == SetFormat.INTERVIEW,
                PracticeSet.status == SetStatus.READY,
            )
            .order_by(PracticeSet.created_at)
        )
    )
    if not rounds:
        return None
    ratings = _round_ratings(session, [r.id for r in rounds])
    # (round, questions, answered, answers that could be stronger)
    stats: list[tuple[PracticeSet, int, int, int]] = []
    for record in rounds:
        total = sum(q.problems is None for q in record.questions)
        rated = ratings.get(record.id, {})
        weak = sum(rating is not Rating.STRONG for rating in rated.values())
        if total:
            stats.append((record, total, len(rated), weak))
    if not stats:
        return None

    def step(record: PracticeSet, title: str, reason: str) -> Step:
        return Step(
            kind=StepKind.ROUND,
            title=f"{title}: {record.name}",
            reason=reason,
            space_id=record.space_id,
            target_id=record.id,
            uses_credit=True,
        )

    under_way = [s for s in stats if 0 < s[2] < s[1]]
    if under_way:
        record, total, answered, _ = under_way[-1]
        return step(record, "Continue your round", f"{answered} of {total} questions answered.")
    fresh = [s for s in stats if s[2] == 0]
    if fresh:
        record, total, _, _ = fresh[-1]
        return step(record, "Start your round", f"{_count(total, 'question')} about your own work.")
    record, _, _, weak = max(stats, key=lambda s: s[3])
    if weak == 0:
        return None
    return step(
        record,
        "Retake your round",
        f"{_count(weak, 'answer')} could be stronger. Last time's ratings are shown as you go.",
    )


def _round_ratings(
    session: Session, set_ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[uuid.UUID, Rating]]:
    """Per round, the rating of each question's latest answer with feedback."""
    rows = session.execute(
        select(QuestionRecord.set_id, ResponseRecord.question_id, ResponseRecord.feedback)
        .join(QuestionRecord, QuestionRecord.id == ResponseRecord.question_id)
        .where(
            QuestionRecord.set_id.in_(set_ids),
            ResponseRecord.status == FeedbackStatus.READY,
        )
        .order_by(ResponseRecord.created_at)
    )
    ratings: dict[uuid.UUID, dict[uuid.UUID, Rating]] = defaultdict(dict)
    for set_id, question_id, feedback in rows:  # oldest first: a later answer replaces it
        ratings[set_id][question_id] = Feedback.model_validate(feedback).rating
    return ratings


# --- Done today ---------------------------------------------------------------------------------

_GROUP = {
    StepKind.MIX: "quiz",
    StepKind.TOPIC: "quiz",
    StepKind.CODING: "coding",
    StepKind.MOCK: "mock",
    StepKind.CONTINUE_MOCK: "mock",
    StepKind.ROUND: "round",
}


def _done(session: Session, since: datetime) -> dict[str, bool]:
    """Which kinds of practice have happened since the day began."""
    quiz = (
        select(Attempt.id)
        .join(PracticeSet)
        .join(Space)
        .where(Space.kind == SpaceKind.DRILLS, Attempt.created_at >= since)
    )
    coding = select(CodeSubmission.id).where(CodeSubmission.created_at >= since)
    mock = select(MockTurn.id).where(MockTurn.role == Role.CANDIDATE, MockTurn.created_at >= since)
    answered = (
        select(ResponseRecord.id)
        .join(QuestionRecord, QuestionRecord.id == ResponseRecord.question_id)
        .join(PracticeSet, PracticeSet.id == QuestionRecord.set_id)
        .join(Space)
        .where(Space.kind == SpaceKind.PERSONAL, ResponseRecord.created_at >= since)
    )
    queries = {"quiz": quiz, "coding": coding, "mock": mock, "round": answered}
    return {name: session.scalar(query.limit(1)) is not None for name, query in queries.items()}


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"
