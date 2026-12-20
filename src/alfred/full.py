"""A full mock interview: timed parts, one after the other, and a report at the end.

The parts are the practice Alfred already has, put on a clock: a coding problem, a system
design interview, then questions about the candidate's own work. A part that has nothing to
offer yet (no "About you" round, say) is left out.

The session stores only which problem, interview or round each part used and when it ran.
The report is read from what was done there in that time: the code submitted, the
interview's scorecard, the feedback on each answer. It is rules, not a model call, so it is
free; the design and "About you" parts cost what they cost on their own pages.
"""

import uuid
from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from alfred import jobs, today
from alfred.coding import CodingProblem, Difficulty
from alfred.db.models import (
    CodeSubmission,
    CodingProblemRecord,
    FeedbackStatus,
    FullInterview,
    JobKind,
    MockInterview,
    MockStatus,
    MockTurn,
    Outcome,
    PracticeSet,
    QuestionRecord,
    ResponseRecord,
    SessionStatus,
    SetFormat,
    SetStatus,
    Space,
    SpaceKind,
)
from alfred.mock import Problem, Role, Scorecard, Stage, opening
from alfred.questions import Feedback, Rating


class PartKind(StrEnum):
    CODING = "coding"
    DESIGN = "design"
    BEHAVIORAL = "behavioral"

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    PartKind.CODING: "Coding",
    PartKind.DESIGN: "System design",
    PartKind.BEHAVIORAL: "About you",
}
# About what each gets in a real interview loop, shortened to fit one sitting.
MINUTES = {PartKind.CODING: 25, PartKind.DESIGN: 25, PartKind.BEHAVIORAL: 15}
# The order a coding problem is preferred in: a medium is the usual interview problem.
_DIFFICULTY_ORDER = [Difficulty.MEDIUM, Difficulty.EASY, Difficulty.HARD]
_RATING_ORDER = [Rating.NEEDS_WORK, Rating.SOLID, Rating.STRONG]
_GRACE = timedelta(minutes=1)  # past the clock before a part counts as over time


class FullInterviewError(Exception):
    """The request can't be done. The message is shown to the candidate as it is."""


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class Part(_Frozen):
    """One timed part, as stored."""

    kind: PartKind
    title: str  # what it is about: the problem's or the round's name
    minutes: int
    space_id: uuid.UUID
    # The coding problem or the round; for design, the mock interview, once the part starts.
    target_id: uuid.UUID | None = None
    problem_id: str | None = None  # design: the mock problem to start
    started_at: datetime | None = None
    ended_at: datetime | None = None


class PartResult(Part):
    """A part with how it went, for the page."""

    label: str
    rating: Rating | None  # None: not rated (not reached, nothing done, or still pending)
    pending: bool  # a scorecard or some feedback is still being written
    lines: list[str]  # how it went, in sentences


class Report(_Frozen):
    id: uuid.UUID
    status: SessionStatus
    created_at: datetime
    current: int | None  # the part under way
    parts: list[PartResult]
    pending: bool
    focus_next: str | None  # once it is over: where to put the next practice


# --- Starting -----------------------------------------------------------------------------------


def start(session: Session, at: datetime) -> FullInterview:
    """A new full interview, its first part started. One already under way is closed, or
    dropped when nothing was done in it: started by mistake, it has nothing to report."""
    parts = _plan(session)
    if not parts:
        raise FullInterviewError(
            "There is nothing to interview you on yet: load the interview-prep tracks first."
        )
    for old in session.scalars(
        select(FullInterview).where(FullInterview.status == SessionStatus.UNDER_WAY)
    ):
        if _untouched(session, old, at):
            _drop(session, old)
        else:
            _close(old, at)
    record = FullInterview(parts=[])
    session.add(record)
    _save(record, [_begin(session, parts[0], at), *parts[1:]])
    session.flush()
    return record


def _plan(session: Session) -> list[Part]:
    tracks = list(
        session.scalars(
            select(Space).where(Space.kind == SpaceKind.DRILLS).order_by(Space.created_at)
        )
    )
    parts: list[Part] = []
    if coding := _pick_coding(tracks):
        problem = CodingProblem.model_validate(coding.data)
        parts.append(
            Part(
                kind=PartKind.CODING,
                title=problem.title,
                minutes=MINUTES[PartKind.CODING],
                space_id=coding.space_id,
                target_id=coding.id,
            )
        )
    if picked := today.pick_mock(tracks):
        track, design = picked
        parts.append(
            Part(
                kind=PartKind.DESIGN,
                title=design.title,
                minutes=MINUTES[PartKind.DESIGN],
                space_id=track.id,
                problem_id=design.id,
            )
        )
    if round_ := _pick_round(session):
        parts.append(
            Part(
                kind=PartKind.BEHAVIORAL,
                title=round_.name,
                minutes=MINUTES[PartKind.BEHAVIORAL],
                space_id=round_.space_id,
                target_id=round_.id,
            )
        )
    return parts


def _pick_coding(tracks: list[Space]) -> CodingProblemRecord | None:
    """A problem never tried, a medium one if there is one; else one tried and not solved;
    else the one solved longest ago."""
    problems = [p for track in tracks for p in track.coding_problems]
    if not problems:
        return None

    def difficulty(record: CodingProblemRecord) -> int:
        return _DIFFICULTY_ORDER.index(CodingProblem.model_validate(record.data).difficulty)

    fresh = [p for p in problems if not p.submissions]
    if fresh:
        return min(fresh, key=difficulty)
    unsolved = [p for p in problems if not any(s.outcome is Outcome.PASSED for s in p.submissions)]
    return min(unsolved or problems, key=lambda p: p.submissions[-1].created_at)


def _pick_round(session: Session) -> PracticeSet | None:
    """The newest "About you" round that has questions."""
    rounds = session.scalars(
        select(PracticeSet)
        .join(Space)
        .where(
            Space.kind == SpaceKind.PERSONAL,
            PracticeSet.format == SetFormat.INTERVIEW,
            PracticeSet.status == SetStatus.READY,
        )
        .order_by(PracticeSet.created_at.desc())
    )
    return next((r for r in rounds if any(q.problems is None for q in r.questions)), None)


def new_mock(space: Space, problem: Problem) -> MockInterview:
    """A mock interview opened with the problem, waiting for the candidate. No model call."""
    return MockInterview(
        space=space,
        problem=problem.model_dump(),
        stage=Stage.REQUIREMENTS,
        status=MockStatus.WAITING,
        cost_usd=0.0,
        turns=[
            MockTurn(
                position=0, role=Role.INTERVIEWER, stage=Stage.REQUIREMENTS, text=opening(problem)
            )
        ],
    )


def _begin(session: Session, part: Part, at: datetime) -> Part:
    """The part with its clock started. A design part gets its mock interview now, not when
    the session was planned, so the candidate first sees the problem when the clock runs."""
    if part.kind is not PartKind.DESIGN:
        return part.model_copy(update={"started_at": at})
    space = session.get_one(Space, part.space_id)
    problem = next(
        (p for p in map(Problem.model_validate, space.problems or []) if p.id == part.problem_id),
        None,
    )
    if problem is None:
        raise FullInterviewError("The design problem is no longer there. Start a new interview.")
    mock = new_mock(space, problem)
    session.add(mock)
    session.flush()
    return part.model_copy(update={"started_at": at, "target_id": mock.id})


# --- Moving on ----------------------------------------------------------------------------------


def advance(session: Session, record: FullInterview, at: datetime) -> None:
    """Ends the part under way and starts the next one, or ends the interview."""
    parts = _parts(record)
    current = _current(parts)
    if record.status is SessionStatus.DONE or current is None:
        raise FullInterviewError("This interview is over.")
    part = parts[current]
    if part.kind is PartKind.DESIGN and part.target_id:
        mock = session.get(MockInterview, part.target_id)
        if mock is not None and mock.status is MockStatus.THINKING:
            raise FullInterviewError("Wait for the interviewer's reply first.")
        if mock is not None:
            _end_mock(session, mock)
    parts[current] = part.model_copy(update={"ended_at": at})
    if current + 1 < len(parts):
        parts[current + 1] = _begin(session, parts[current + 1], at)
    else:
        record.status = SessionStatus.DONE
    _save(record, parts)


def _end_mock(session: Session, mock: MockInterview) -> None:
    """Asks for the scorecard, if the interview got far enough to have one."""
    answered = any(t.role is Role.CANDIDATE for t in mock.turns)
    if mock.status is MockStatus.WAITING and answered:
        mock.status, mock.error = MockStatus.SCORING, None
        jobs.enqueue(session, JobKind.MOCK_SCORE, mock.id)


def _close(record: FullInterview, at: datetime) -> None:
    """Ends an interview left unfinished: the part under way stops, later ones never ran."""
    parts = _parts(record)
    current = _current(parts)
    if current is not None:
        parts[current] = parts[current].model_copy(update={"ended_at": at})
    record.status = SessionStatus.DONE
    _save(record, parts)


def _untouched(session: Session, record: FullInterview, at: datetime) -> bool:
    """Still on its first part, with nothing submitted, said or answered in it."""
    parts = _parts(record)
    if _current(parts) != 0:
        return False
    first = _result(session, parts[0], at)
    return first.rating is None and not first.pending and not first.lines


def _drop(session: Session, record: FullInterview) -> None:
    first = _parts(record)[0]
    # The design interview made for it holds only the interviewer's opening line.
    mock = session.get(MockInterview, first.target_id) if first.kind is PartKind.DESIGN else None
    if mock is not None:
        session.delete(mock)
    session.delete(record)


def _parts(record: FullInterview) -> list[Part]:
    return [Part.model_validate(part) for part in record.parts]


def _save(record: FullInterview, parts: list[Part]) -> None:
    # Only the stored fields: a PartResult must not leak its report into the row.
    record.parts = [Part.model_validate(p.model_dump()).model_dump(mode="json") for p in parts]


def _current(parts: list[Part]) -> int | None:
    return next((n for n, p in enumerate(parts) if p.started_at and not p.ended_at), None)


# --- The report ---------------------------------------------------------------------------------


def report(session: Session, record: FullInterview, at: datetime) -> Report:
    parts = _parts(record)
    results = [_result(session, part, at) for part in parts]
    done = record.status is SessionStatus.DONE
    pending = any(r.pending for r in results)
    return Report(
        id=record.id,
        status=record.status,
        created_at=record.created_at,
        current=None if done else _current(parts),
        parts=results,
        pending=pending,
        focus_next=_focus(results) if done and not pending else None,
    )


def _result(session: Session, part: Part, at: datetime) -> PartResult:
    if part.started_at is None:
        rating, pending, lines = None, False, []
    else:
        until = part.ended_at or at
        read = {
            PartKind.CODING: _coding_result,
            PartKind.DESIGN: _design_result,
            PartKind.BEHAVIORAL: _behavioral_result,
        }[part.kind]
        rating, pending, lines = read(session, part, part.started_at, until)
        over = until - part.started_at - timedelta(minutes=part.minutes)
        if part.ended_at and over > _GRACE:
            lines.append(f"You ran {_minutes(over)} over the {part.minutes} minutes.")
    return PartResult(
        **part.model_dump(), label=part.kind.label, rating=rating, pending=pending, lines=lines
    )


_Read = tuple[Rating | None, bool, list[str]]


def _coding_result(session: Session, part: Part, start: datetime, until: datetime) -> _Read:
    submissions = list(
        session.scalars(
            select(CodeSubmission)
            .where(
                CodeSubmission.problem_id == part.target_id,
                CodeSubmission.created_at >= start,
                CodeSubmission.created_at <= until,
            )
            .order_by(CodeSubmission.created_at)
        )
    )
    if not submissions:
        if part.ended_at is None:
            return None, False, []
        return Rating.NEEDS_WORK, False, ["No code was submitted."]
    solved = next((s for s in submissions if s.outcome is Outcome.PASSED), None)
    tries = f"on submission {submissions.index(solved) + 1}" if solved else ""
    if solved:
        took = solved.created_at - start
        in_time = took <= timedelta(minutes=part.minutes) + _GRACE
        line = f"Solved in {_minutes(took)}, {tries}: all {solved.total} checks passed."
        return (Rating.STRONG if in_time else Rating.SOLID), False, [line]
    best = max(submissions, key=lambda s: s.passed)
    line = f"Not solved: {best.passed} of {best.total} checks passed on your best submission."
    return (None if part.ended_at is None else Rating.NEEDS_WORK), False, [line]


def _design_result(session: Session, part: Part, start: datetime, until: datetime) -> _Read:
    mock = session.get(MockInterview, part.target_id) if part.target_id else None
    if mock is None:
        return None, False, ["The interview was deleted."]
    answers = sum(t.role is Role.CANDIDATE for t in mock.turns)
    if mock.scorecard:
        card = Scorecard.model_validate(mock.scorecard)
        return card.overall, False, [card.summary, *(f"Next: {f}" for f in card.focus_next)]
    if mock.status is MockStatus.SCORING:
        return None, True, ["Your scorecard is being written."]
    if part.ended_at is None:
        return None, False, []
    if answers == 0:
        return Rating.NEEDS_WORK, False, ["You didn't answer the interviewer."]
    reason = mock.error or "It can be finished on the interview's own page."
    return None, False, [f"The scorecard wasn't written. {reason}"]


def _behavioral_result(session: Session, part: Part, start: datetime, until: datetime) -> _Read:
    questions = session.scalar(select(PracticeSet).where(PracticeSet.id == part.target_id))
    total = sum(q.problems is None for q in questions.questions) if questions else 0
    rows = session.execute(
        select(ResponseRecord.question_id, ResponseRecord.status, ResponseRecord.feedback)
        .join(QuestionRecord, QuestionRecord.id == ResponseRecord.question_id)
        .where(
            QuestionRecord.set_id == part.target_id,
            ResponseRecord.created_at >= start,
            ResponseRecord.created_at <= until,
        )
        .order_by(ResponseRecord.created_at)
    )
    latest = {question_id: (status, feedback) for question_id, status, feedback in rows}
    if not latest:
        if part.ended_at is None:
            return None, False, []
        return Rating.NEEDS_WORK, False, ["No question was answered."]
    ratings = [
        Feedback.model_validate(feedback).rating
        for status, feedback in latest.values()
        if status is FeedbackStatus.READY and feedback
    ]
    waiting = sum(
        status in (FeedbackStatus.QUEUED, FeedbackStatus.READING) for status, _ in latest.values()
    )
    counts = [
        f"{ratings.count(rating)} {rating.value.replace('_', ' ')}"
        for rating in reversed(_RATING_ORDER)
        if rating in ratings
    ]
    line = f"{len(latest)} of {total} questions answered"
    line += f": {', '.join(counts)}." if counts else "."
    lines = [line]
    if waiting:
        lines.append("Feedback is still being written.")
    if not ratings:
        return None, bool(waiting), lines
    # A question left out counts against the round only when the part was ended with time
    # still on its clock: running out of time is not the same as skipping.
    skipped = total - len(latest)
    early = part.ended_at is not None and until - start < timedelta(minutes=part.minutes)
    if skipped > 0 and early:
        left = "1 question was" if skipped == 1 else f"{skipped} questions were"
        lines.append(f"{left} skipped with time left, and counted as needs work.")
        ratings += [Rating.NEEDS_WORK] * skipped
    # The middle rating, the lower one of two: one strong answer doesn't carry a round.
    ranked = sorted(ratings, key=_RATING_ORDER.index)
    return ranked[(len(ranked) - 1) // 2], bool(waiting), lines


def _focus(results: list[PartResult]) -> str | None:
    """Where to practise next: the weakest part that was rated, the earliest on a tie."""
    rated = [r for r in results if r.rating is not None]
    if not rated:
        return None
    weakest = min(rated, key=lambda r: _RATING_ORDER.index(r.rating or Rating.STRONG))
    if weakest.rating is Rating.STRONG:
        return "Every part was strong. Take the next one with harder problems."
    advice = {
        PartKind.CODING: "solve the problem again untimed, then one more of the same pattern",
        PartKind.DESIGN: "read the scorecard's stages, then take another design interview",
        PartKind.BEHAVIORAL: "retake the round: the feedback shows a stronger version of "
        "each answer",
    }[weakest.kind]
    return f"{weakest.label} was the weakest part. Next: {advice}."


def _minutes(span: timedelta) -> str:
    minutes = max(round(span.total_seconds() / 60), 1)
    return f"{minutes} minute" if minutes == 1 else f"{minutes} minutes"
