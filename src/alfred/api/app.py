"""The HTTP API. A thin shell: it stores requests and queues jobs; the worker does the work.
It also serves the built frontend, when there is one, so one process delivers the whole app.

There are no accounts yet, so run it on localhost only.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, UploadFile, status
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import TypeAdapter
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, selectinload
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.types import ASGIApp, Receive, Scope, Send

from alfred import full, jobs, mix, today, uploads
from alfred.api.schemas import (
    AnswerOut,
    AskIn,
    AskOut,
    AskSourceOut,
    AttemptIn,
    AttemptOut,
    CodingDetail,
    CodingSummary,
    DocumentOut,
    DocumentPages,
    FeedbackOut,
    FlagIn,
    FollowUpOut,
    ImportIn,
    ImportOut,
    InterviewOut,
    MixIn,
    MockDetail,
    MockIn,
    MockSummary,
    MockTurnIn,
    MockTurnOut,
    MultipleChoiceOut,
    PageOut,
    ProblemOut,
    QuestionOut,
    ReplyIn,
    ResponseIn,
    ResponseOut,
    Score,
    SetDetail,
    SetIn,
    SetSummary,
    SourceOut,
    SpaceDetail,
    SpaceIn,
    SpaceSummary,
    SubmissionIn,
    SubmissionOut,
    TrueFalseOut,
)
from alfred.coding import CodingProblem
from alfred.coding.review import CodeReview
from alfred.config import get_settings
from alfred.db.models import (
    Answer,
    Ask,
    Attempt,
    CodeSubmission,
    CodingProblemRecord,
    DocumentRecord,
    DocumentStatus,
    FeedbackStatus,
    FullInterview,
    HelpStatus,
    ImportRecord,
    JobKind,
    MockInterview,
    MockStatus,
    MockTurn,
    Outcome,
    PracticeSet,
    QuestionRecord,
    ResponseRecord,
    SetFormat,
    SetStatus,
    Space,
    SpaceKind,
    now,
)
from alfred.db.session import Sessions, make_sessions
from alfred.ingest import Document, IngestError, Limits
from alfred.ingest.detect import detect_format
from alfred.mock import Problem, Role, Scorecard
from alfred.questions import (
    AnyQuestion,
    Feedback,
    InterviewQuestion,
    MultipleChoice,
    Question,
    Rating,
    TopicMap,
)
from alfred.questions.ask import Answer as AskAnswer

MAX_UPLOAD_BYTES = Limits().max_bytes
_CHUNK = 1024 * 1024
_QUESTION: TypeAdapter[AnyQuestion] = TypeAdapter(AnyQuestion)

router = APIRouter(prefix="/api")


def _session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


Db = Annotated[Session, Depends(_session)]


def create_app(
    sessions: Sessions | None = None,
    upload_dir: Path | None = None,
    web_dir: Path | None = None,
) -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Alfred", version="0.1.0")
    app.state.sessions = sessions or make_sessions()
    app.state.upload_dir = upload_dir or settings.alfred_upload_dir
    app.include_router(router)
    app.add_middleware(_UploadLimit)

    web_dir = web_dir or settings.alfred_web_dir
    if (web_dir / "index.html").is_file():
        # Mounted last: the API routes above are matched first.
        app.mount("/", _Frontend(directory=web_dir, html=True))
    return app


class _Frontend(StaticFiles):
    """The built frontend. It is a single-page app: its pages, like /courses/123, exist only
    in the browser, so any path that isn't a file gets index.html and the app takes over."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as e:
            # An unknown API path stays a 404; it must not answer with a web page.
            if e.status_code != status.HTTP_404_NOT_FOUND or path.startswith("api/"):
                raise
            return await super().get_response("index.html", scope)


class _UploadLimit:
    """Refuse an oversized upload from its Content-Length, before reading any of it."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            declared = dict(scope["headers"]).get(b"content-length", b"0")
            # The form around the file adds a little to its size.
            if declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES + _CHUNK:
                response = PlainTextResponse(_too_large(), status.HTTP_413_CONTENT_TOO_LARGE)
                await response(scope, receive, send)
                return
        await self._app(scope, receive, send)


def _too_large() -> str:
    return f"The file is larger than the {MAX_UPLOAD_BYTES // _CHUNK} MB limit."


# --- Spaces ---------------------------------------------------------------------------------


@router.get("/health")
def health(db: Db) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@router.get("/spaces")
def list_spaces(db: Db, kind: SpaceKind | None = None) -> list[SpaceSummary]:
    """All study spaces, oldest first; with `kind`, only spaces of that kind."""
    query = (
        select(Space)
        .options(selectinload(Space.documents), selectinload(Space.sets))
        .order_by(Space.created_at)
    )
    if kind is not None:
        query = query.where(Space.kind == kind)
    return [
        SpaceSummary(
            id=s.id,
            kind=s.kind,
            name=s.name,
            documents=len(s.documents),
            sets=len(s.sets),
            created_at=s.created_at,
        )
        for s in db.scalars(query)
    ]


@router.post("/spaces", status_code=status.HTTP_201_CREATED)
def create_space(body: SpaceIn, db: Db) -> SpaceSummary:
    if body.kind is SpaceKind.DRILLS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, _BUILT_IN)
    space = Space(kind=body.kind, name=body.name)
    db.add(space)
    db.commit()
    return SpaceSummary(
        id=space.id,
        kind=space.kind,
        name=space.name,
        documents=0,
        sets=0,
        created_at=space.created_at,
    )


@router.get("/spaces/{space_id}")
def get_space(space_id: uuid.UUID, db: Db) -> SpaceDetail:
    space = _get(db, Space, space_id)
    set_ids = [s.id for s in space.sets]
    counts, answered = _question_counts(db, set_ids), _answered_counts(db, set_ids)
    return SpaceDetail(
        id=space.id,
        kind=space.kind,
        name=space.name,
        documents=[_document_out(d) for d in space.documents],
        sets=[
            SetSummary(**_set_summary(s, counts.get(s.id, 0), answered.get(s.id, 0)))
            for s in space.sets
        ],
        imports=[_import_out(i) for i in space.imports],
        problems=[ProblemOut(id=p.id, title=p.title, prompt=p.prompt) for p in _problems(space)],
        mock_interviews=[MockSummary(**_mock_summary(m)) for m in space.mock_interviews],
        coding=[CodingSummary(**_coding_summary(p)) for p in space.coding_problems],
        strengths=today.strengths(db, space) if space.kind is SpaceKind.DRILLS else [],
        review=today.review_counts(db, space),
    )


@router.delete("/spaces/{space_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_space(space_id: uuid.UUID, db: Db, request: Request) -> None:
    """Deletes the space with its documents, practice sets and attempts."""
    space = _get(db, Space, space_id)
    _refuse_built_in(space)
    document_ids = [d.id for d in space.documents]
    db.delete(space)
    db.commit()
    for document_id in document_ids:  # uploads still waiting to be parsed
        uploads.discard(request.app.state.upload_dir, document_id)


# --- Today ---------------------------------------------------------------------------------------


@router.get("/today")
def get_today(db: Db, since: datetime | None = None) -> today.Today:
    """The interview-prep plan for today, and each track's progress. `since` is when the
    user's day began (their local midnight); without it, midnight UTC."""
    if since is None:
        since = now().replace(hour=0, minute=0, second=0, microsecond=0)
    elif since.tzinfo is None:
        since = since.replace(tzinfo=UTC)
    return today.today(db, since)


# --- Mock interviews ---------------------------------------------------------------------------


@router.post("/spaces/{space_id}/mock-interviews", status_code=status.HTTP_201_CREATED)
def start_mock(space_id: uuid.UUID, body: MockIn, db: Db) -> MockDetail:
    """Starts a mock interview: the interviewer's opening comes from the problem, so it is
    ready at once and waits for the candidate."""
    space = _get(db, Space, space_id)
    problem = next((p for p in _problems(space) if p.id == body.problem_id), None)
    if problem is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such interview problem here.")
    record = full.new_mock(space, problem)
    db.add(record)
    db.commit()
    return _mock_detail(record)


@router.get("/mock-interviews/{interview_id}")
def get_mock(interview_id: uuid.UUID, db: Db) -> MockDetail:
    return _mock_detail(_get(db, MockInterview, interview_id))


@router.post("/mock-interviews/{interview_id}/turns", status_code=status.HTTP_202_ACCEPTED)
def answer_mock(interview_id: uuid.UUID, body: MockTurnIn, db: Db) -> MockDetail:
    """Adds the candidate's message and queues the interviewer's reply. Poll the interview."""
    record = _waiting(db, interview_id)
    if record.turns[-1].role is Role.CANDIDATE:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The last reply failed: try it again before going on."
        )
    record.turns.append(
        MockTurn(
            position=len(record.turns),
            role=Role.CANDIDATE,
            stage=record.stage,
            text=body.text,
            move_on=body.move_on,
        )
    )
    return _queue_mock(db, record, MockStatus.THINKING, JobKind.MOCK_REPLY)


@router.post("/mock-interviews/{interview_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_mock(interview_id: uuid.UUID, db: Db) -> MockDetail:
    """Asks for the interviewer's reply again, after it failed."""
    record = _waiting(db, interview_id)
    if record.turns[-1].role is not Role.CANDIDATE:
        raise HTTPException(status.HTTP_409_CONFLICT, "There is no reply to try again.")
    return _queue_mock(db, record, MockStatus.THINKING, JobKind.MOCK_REPLY)


@router.post("/mock-interviews/{interview_id}/finish", status_code=status.HTTP_202_ACCEPTED)
def finish_mock(interview_id: uuid.UUID, db: Db) -> MockDetail:
    """Ends the interview where it is and queues the scorecard."""
    record = _waiting(db, interview_id)
    if not any(t.role is Role.CANDIDATE for t in record.turns):
        raise HTTPException(status.HTTP_409_CONFLICT, "Answer at least once before ending.")
    return _queue_mock(db, record, MockStatus.SCORING, JobKind.MOCK_SCORE)


def _waiting(db: Session, interview_id: uuid.UUID) -> MockInterview:
    record = _get(db, MockInterview, interview_id)
    if record.status in (MockStatus.THINKING, MockStatus.SCORING):
        raise HTTPException(status.HTTP_409_CONFLICT, "Wait for the interviewer first.")
    if record.status is MockStatus.DONE:
        raise HTTPException(status.HTTP_409_CONFLICT, "This interview is over.")
    return record


def _queue_mock(
    db: Session, record: MockInterview, next_status: MockStatus, kind: JobKind
) -> MockDetail:
    record.status, record.error = next_status, None
    jobs.enqueue(db, kind, record.id)
    db.commit()
    return _mock_detail(record)


def _problems(space: Space) -> list[Problem]:
    return [Problem.model_validate(p) for p in space.problems or []]


def _mock_summary(record: MockInterview) -> dict[str, Any]:
    problem = Problem.model_validate(record.problem)
    scorecard = Scorecard.model_validate(record.scorecard) if record.scorecard else None
    return {
        "id": record.id,
        "problem_id": problem.id,
        "title": problem.title,
        "status": record.status,
        "stage": record.stage,
        "answers": sum(t.role is Role.CANDIDATE for t in record.turns),
        "overall": scorecard.overall if scorecard else None,
        "created_at": record.created_at,
    }


def _mock_detail(record: MockInterview) -> MockDetail:
    space = record.space
    return MockDetail(
        **_mock_summary(record),
        space_id=space.id,
        space_name=space.name,
        error=record.error,
        cost_usd=record.cost_usd,
        turns=[MockTurnOut(role=t.role, stage=t.stage, text=t.text) for t in record.turns],
        scorecard=Scorecard.model_validate(record.scorecard) if record.scorecard else None,
    )


# --- Coding problems ---------------------------------------------------------------------------


@router.get("/coding/{problem_id}")
def get_coding(problem_id: uuid.UUID, db: Db) -> CodingDetail:
    record = _get(db, CodingProblemRecord, problem_id)
    problem = CodingProblem.model_validate(record.data)
    latest = record.submissions[-1] if record.submissions else None
    return CodingDetail(
        **_coding_summary(record),
        space_id=record.space.id,
        space_name=record.space.name,
        function=problem.function,
        statement=problem.statement.strip(),
        starter=problem.starter.strip() + "\n",
        solution=problem.solution.strip() + "\n",
        complexity=problem.complexity,
        hints=problem.hints,
        compare=problem.compare,
        params=problem.params,
        returns=problem.returns,
        examples=problem.examples,
        tests=problem.tests,
        speed=problem.speed,
        last_code=latest.code if latest else None,
        history=[_submission_out(s) for s in reversed(record.submissions[-HISTORY:])],
    )


@router.post("/coding/{problem_id}/submissions", status_code=status.HTTP_201_CREATED)
def submit_code(problem_id: uuid.UUID, body: SubmissionIn, db: Db) -> SubmissionOut:
    """Records code the browser ran against every case and the speed test, with its result."""
    record = _get(db, CodingProblemRecord, problem_id)
    checks = CodingProblem.model_validate(record.data).checks
    if body.total != checks:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"This problem has {checks} checks."
        )
    submission = CodeSubmission(
        code=body.code, outcome=body.outcome, passed=body.passed, total=body.total
    )
    record.submissions.append(submission)
    db.commit()
    return _submission_out(submission)


@router.get("/coding/submissions/{submission_id}")
def get_submission(submission_id: uuid.UUID, db: Db) -> SubmissionOut:
    return _submission_out(_get(db, CodeSubmission, submission_id))


@router.post("/coding/submissions/{submission_id}/review", status_code=status.HTTP_202_ACCEPTED)
def review_submission(submission_id: uuid.UUID, db: Db) -> SubmissionOut:
    """Queues Alfred's review of the code: its complexity, what holds up and what to change.
    One model call. Poll the submission. Asking again after a failure tries again; a review
    already written or under way is returned as it is."""
    record = _get(db, CodeSubmission, submission_id)
    if record.review_status in (None, HelpStatus.FAILED):
        record.review_status, record.review_error = HelpStatus.QUEUED, None
        jobs.enqueue(db, JobKind.REVIEW_CODE, record.id)
        db.commit()
    return _submission_out(record)


HISTORY = 10  # submissions shown on a problem's page


def _coding_summary(record: CodingProblemRecord) -> dict[str, Any]:
    problem = CodingProblem.model_validate(record.data)
    return {
        "id": record.id,
        "title": problem.title,
        "pattern": problem.pattern,
        "pattern_label": problem.pattern.label,
        "difficulty": problem.difficulty,
        "submissions": len(record.submissions),
        "solved": any(s.outcome is Outcome.PASSED for s in record.submissions),
        "due_again": today.due_again(record),
    }


def _submission_out(record: CodeSubmission) -> SubmissionOut:
    return SubmissionOut(
        id=record.id,
        outcome=record.outcome,
        passed=record.passed,
        total=record.total,
        review_status=record.review_status,
        review=CodeReview.model_validate(record.review) if record.review else None,
        review_error=record.review_error,
        created_at=record.created_at,
    )


# --- Full interviews ----------------------------------------------------------------------------

RECENT_INTERVIEWS = 5


@router.post("/full-interviews", status_code=status.HTTP_201_CREATED)
def start_full_interview(db: Db) -> full.Report:
    """Starts a timed interview in parts: coding, system design, then "About you", each
    where there is something to ask. The first part's clock starts now."""
    at = now()
    try:
        record = full.start(db, at)
    except full.FullInterviewError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return full.report(db, record, at)


@router.get("/full-interviews")
def list_full_interviews(db: Db) -> list[full.Report]:
    """The latest full interviews, newest first. One under way, if any, is the first."""
    at = now()
    records = db.scalars(
        select(FullInterview).order_by(FullInterview.created_at.desc()).limit(RECENT_INTERVIEWS)
    )
    return [full.report(db, record, at) for record in records]


@router.get("/full-interviews/{interview_id}")
def get_full_interview(interview_id: uuid.UUID, db: Db) -> full.Report:
    return full.report(db, _get(db, FullInterview, interview_id), now())


@router.post("/full-interviews/{interview_id}/next")
def next_part(interview_id: uuid.UUID, db: Db) -> full.Report:
    """Ends the part under way and starts the next one; after the last, ends the interview."""
    record = _get(db, FullInterview, interview_id)
    at = now()
    try:
        full.advance(db, record, at)
    except full.FullInterviewError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.commit()
    return full.report(db, record, at)


# --- Documents -------------------------------------------------------------------------------


@router.post("/spaces/{space_id}/documents", status_code=status.HTTP_202_ACCEPTED)
def upload_document(space_id: uuid.UUID, file: UploadFile, db: Db, request: Request) -> DocumentOut:
    """Stores the file and queues it for parsing. Poll the space to follow its status."""
    space = _get(db, Space, space_id)
    _refuse_built_in(space)
    record = DocumentRecord(space=space, name=uploads.safe_name(file.filename))
    db.add(record)
    db.flush()  # assigns the id that names the upload's folder

    upload_dir: Path = request.app.state.upload_dir
    path = uploads.upload_path(upload_dir, record.id, record.name)
    try:
        _save(file, path)
        detect_format(path)  # refuse other file types now, not minutes later in the worker
    except HTTPException:
        uploads.discard(upload_dir, record.id)
        raise
    except IngestError as e:
        uploads.discard(upload_dir, record.id)
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(e)) from e

    jobs.enqueue(db, JobKind.INGEST_DOCUMENT, record.id)
    db.commit()
    return _document_out(record)


def _save(file: UploadFile, path: Path) -> None:
    path.parent.mkdir(parents=True)
    size = 0
    with path.open("wb") as out:
        while chunk := file.file.read(_CHUNK):
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, _too_large())
            out.write(chunk)
    if size == 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty.")


@router.get("/documents/{document_id}/pages")
def get_document_pages(document_id: uuid.UUID, db: Db) -> DocumentPages:
    record = _get(db, DocumentRecord, document_id)
    if record.status is not DocumentStatus.READY:
        raise HTTPException(status.HTTP_409_CONFLICT, "This document is not ready yet.")
    document = Document.model_validate(record.content)
    return DocumentPages(
        id=record.id,
        name=record.name,
        unit=document.unit,
        pages=[
            PageOut(number=p.number, text=p.text, issues=list(p.issues)) for p in document.pages
        ],
    )


# --- Imports ---------------------------------------------------------------------------------


@router.post("/spaces/{space_id}/imports", status_code=status.HTTP_202_ACCEPTED)
def create_import(space_id: uuid.UUID, body: ImportIn, db: Db) -> ImportOut:
    """Queues fetching a website or a GitHub account. What it finds becomes documents, read
    like uploads. Poll the space to follow its status."""
    space = _get(db, Space, space_id)
    _refuse_built_in(space)
    record = ImportRecord(space_id=space.id, kind=body.kind, source=body.source)
    db.add(record)
    db.flush()
    jobs.enqueue(db, JobKind.IMPORT_SOURCES, record.id)
    db.commit()
    return _import_out(record)


# --- Practice sets ---------------------------------------------------------------------------


@router.post("/spaces/{space_id}/sets", status_code=status.HTTP_202_ACCEPTED)
def create_set(space_id: uuid.UUID, body: SetIn, db: Db) -> SetSummary:
    """Queues question generation. Poll the set to follow its status."""
    space = _get(db, Space, space_id)
    chosen = set(body.document_ids)
    documents = [d for d in space.documents if d.id in chosen]
    if len(documents) != len(chosen):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "A chosen document is not in this space."
        )
    if waiting := [d.name for d in documents if d.status is not DocumentStatus.READY]:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Not ready yet: {', '.join(waiting)}")
    # "About you" is practiced as interviews, courses and drills as quizzes.
    interview = body.format is SetFormat.INTERVIEW
    if interview != (space.kind is SpaceKind.PERSONAL):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Interview rounds are for About you; courses and drills use quiz formats.",
        )

    rounds = sum(s.format is SetFormat.INTERVIEW for s in space.sets)
    default_name = f"Interview round {rounds + 1}" if interview else _default_name(documents)
    record = PracticeSet(
        space=space,
        name=body.name or default_name,
        count=body.count,
        format=body.format,
        documents=documents,
    )
    db.add(record)
    db.flush()
    jobs.enqueue(db, JobKind.GENERATE_SET, record.id)
    db.commit()
    return SetSummary(**_set_summary(record, 0, 0))


@router.post("/spaces/{space_id}/mixes", status_code=status.HTTP_201_CREATED)
def create_mix(space_id: uuid.UUID, body: MixIn, db: Db) -> SetSummary:
    """A set from the questions the space already has: the ones answered wrong first, then
    new ones across its documents. Free: nothing is written, so it is ready at once."""
    space = _get(db, Space, space_id)
    record = mix.make_mix(db, space, body.count)
    if record is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "There are no quiz questions to mix yet.")
    db.commit()
    return SetSummary(**_set_summary(record, len(record.questions), 0))


def _default_name(documents: list[DocumentRecord]) -> str:
    first = Path(documents[0].name).stem
    more = f" + {len(documents) - 1} more" if len(documents) > 1 else ""
    return f"{first[: 200 - len(more)]}{more}"


@router.get("/sets/{set_id}")
def get_set(set_id: uuid.UUID, db: Db) -> SetDetail:
    record = _get(db, PracticeSet, set_id)
    ratings = _last_ratings(db, [q.id for q in record.questions])
    items = _question_outs(record, ratings)
    return SetDetail(
        **_set_summary(record, len(items), len(ratings)),
        space_id=record.space_id,
        space_kind=record.space.kind,
        space_name=record.space.name,
        items=items,
    )


@router.post("/sets/{set_id}/attempts", status_code=status.HTTP_201_CREATED)
def submit_attempt(set_id: uuid.UUID, body: AttemptIn, db: Db) -> AttemptOut:
    """Grades one run through the set. Questions left out count as skipped."""
    record = _get(db, PracticeSet, set_id)
    if record.status is not SetStatus.READY:
        raise HTTPException(status.HTTP_409_CONFLICT, "This practice set is not ready yet.")
    if record.format is SetFormat.INTERVIEW:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Interview questions are answered one at a time."
        )
    questions = {
        q.id: question
        for q in record.questions
        if q.problems is None and not isinstance(question := _question(q), InterviewQuestion)
    }
    given = {a.question_id: a.answer for a in body.answers}
    if set(given) - set(questions):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "An answer is for a question not in this set."
        )

    answers = [
        Answer(question_id=qid, given=given.get(qid), correct=_is_correct(q, given.get(qid)))
        for qid, q in questions.items()
    ]
    attempt = Attempt(
        set=record, correct=sum(a.correct for a in answers), total=len(answers), answers=answers
    )
    db.add(attempt)
    db.commit()
    return AttemptOut(
        id=attempt.id,
        correct=attempt.correct,
        total=attempt.total,
        answers=[
            AnswerOut(question_id=a.question_id, given=a.given, correct=a.correct) for a in answers
        ],
    )


def _is_correct(question: Question, given: int | bool | None) -> bool:
    # bool is a kind of int in Python, so the types are compared too: true is not option 1.
    return type(given) is type(question.answer) and given == question.answer


@router.post("/questions/{question_id}/responses", status_code=status.HTTP_202_ACCEPTED)
def answer_question(question_id: uuid.UUID, body: ResponseIn, db: Db) -> ResponseOut:
    """Queues feedback on a typed answer to an interview question. Poll the response."""
    question = _get(db, QuestionRecord, question_id)
    if question.problems is not None or question.data.get("type") != "interview":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only interview questions take a typed answer."
        )
    record = ResponseRecord(question_id=question.id, text=body.text, depth=body.follow_ups)
    db.add(record)
    db.flush()
    jobs.enqueue(db, JobKind.GIVE_FEEDBACK, record.id)
    db.commit()
    return _response_out(record)


@router.get("/responses/{response_id}")
def get_response(response_id: uuid.UUID, db: Db) -> ResponseOut:
    return _response_out(_get(db, ResponseRecord, response_id))


@router.post("/responses/{response_id}/replies", status_code=status.HTTP_202_ACCEPTED)
def reply_to_follow_up(response_id: uuid.UUID, body: ReplyIn, db: Db) -> ResponseOut:
    """Answers the interviewer's follow-up and queues what comes next: another follow-up,
    or the feedback. Poll the response."""
    record = _asked(db, response_id)
    record.follow_ups = [*record.follow_ups[:-1], {**record.follow_ups[-1], "answer": body.text}]
    return _requeue(db, record)


@router.post("/responses/{response_id}/finish", status_code=status.HTTP_202_ACCEPTED)
def skip_follow_ups(response_id: uuid.UUID, db: Db) -> ResponseOut:
    """Leaves the follow-up unanswered and queues the feedback on what was said so far."""
    record = _asked(db, response_id)
    record.follow_ups = record.follow_ups[:-1]
    record.depth = len(record.follow_ups)
    return _requeue(db, record)


@router.post("/responses/{response_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_response(response_id: uuid.UUID, db: Db) -> ResponseOut:
    """Asks again for the follow-up or the feedback that failed. Nothing typed is lost."""
    record = _get(db, ResponseRecord, response_id)
    if record.status is not FeedbackStatus.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Nothing failed here.")
    return _requeue(db, record)


def _asked(db: Session, response_id: uuid.UUID) -> ResponseRecord:
    record = _get(db, ResponseRecord, response_id)
    if record.status is not FeedbackStatus.ASKED:
        raise HTTPException(status.HTTP_409_CONFLICT, "There is no follow-up to answer.")
    return record


def _requeue(db: Session, record: ResponseRecord) -> ResponseOut:
    record.status, record.error = FeedbackStatus.QUEUED, None
    jobs.enqueue(db, JobKind.GIVE_FEEDBACK, record.id)
    db.commit()
    return _response_out(record)


def _response_out(record: ResponseRecord) -> ResponseOut:
    feedback = None
    if record.feedback is not None:
        given = Feedback.model_validate(record.feedback)
        feedback = FeedbackOut.model_validate(given.model_dump())
    return ResponseOut(
        id=record.id,
        question_id=record.question_id,
        text=record.text,
        follow_ups=[FollowUpOut.model_validate(asked) for asked in record.follow_ups],
        depth=record.depth,
        status=record.status,
        error=record.error,
        feedback=feedback,
        created_at=record.created_at,
    )


@router.post("/questions/{question_id}/asks", status_code=status.HTTP_202_ACCEPTED)
def ask_alfred(question_id: uuid.UUID, body: AskIn, db: Db) -> AskOut:
    """Queues Alfred's answer to something the student asks about a practice question,
    from the document the question was written from. One model call. Poll the list."""
    question = _get(db, QuestionRecord, question_id)
    record = Ask(question_id=question.id, text=body.text)
    db.add(record)
    db.flush()
    jobs.enqueue(db, JobKind.ANSWER_ASK, record.id)
    db.commit()
    return _ask_out(record)


@router.get("/questions/{question_id}/asks")
def list_asks(question_id: uuid.UUID, db: Db) -> list[AskOut]:
    """What was asked about a question, oldest first. A copy in a mixed set and the question
    it was copied from share one list."""
    question = _get(db, QuestionRecord, question_id)
    original = question.source_id or question.id
    same = select(QuestionRecord.id).where(
        (QuestionRecord.id == original) | (QuestionRecord.source_id == original)
    )
    records = db.scalars(
        select(Ask).where(Ask.question_id.in_(same)).order_by(Ask.created_at, Ask.id)
    )
    return [_ask_out(record) for record in records]


def _ask_out(record: Ask) -> AskOut:
    answer = AskAnswer.model_validate(record.answer) if record.answer else None
    source = None
    if answer and answer.source:
        document = record.question.document
        source = AskSourceOut.model_validate(
            {
                "document_name": document.name,
                "unit": document.unit,
                "page": answer.source.page,
                "quote": answer.source.quote,
            }
        )
    return AskOut(
        id=record.id,
        question_id=record.question_id,
        text=record.text,
        status=record.status,
        error=record.error,
        answer=answer.text if answer else None,
        source=source,
        notes=list(answer.notes) if answer else [],
        created_at=record.created_at,
    )


@router.put("/questions/{question_id}/flag", status_code=status.HTTP_204_NO_CONTENT)
def flag_question(question_id: uuid.UUID, body: FlagIn, db: Db) -> None:
    """Reports a problem with a question, or takes the report back."""
    record = _get(db, QuestionRecord, question_id)
    record.flagged_at = (record.flagged_at or now()) if body.flagged else None
    db.commit()


# --- Helpers ---------------------------------------------------------------------------------


_BUILT_IN = "Drills are built in: their notes and question banks come with Alfred."


def _refuse_built_in(space: Space) -> None:
    """Drill spaces are loaded from alfred/drills, so they can't be changed or deleted here."""
    if space.kind is SpaceKind.DRILLS:
        raise HTTPException(status.HTTP_409_CONFLICT, _BUILT_IN)


def _get[T](db: Session, model: type[T], record_id: uuid.UUID) -> T:
    record = db.get(model, record_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found.")
    return record


def _import_out(record: ImportRecord) -> ImportOut:
    return ImportOut(
        id=record.id,
        kind=record.kind,
        source=record.source,
        status=record.status,
        error=record.error,
        documents=record.documents,
        skipped=record.skipped or [],
        created_at=record.created_at,
    )


def _document_out(record: DocumentRecord) -> DocumentOut:
    return DocumentOut.model_validate(
        {
            "id": record.id,
            "name": record.name,
            "url": record.url,
            "status": record.status,
            "error": record.error,
            "format": record.format,
            "unit": record.unit,
            "pages": record.pages,
            "flagged_pages": record.flagged_pages,
            "topics": record.topic_count,
            "created_at": record.created_at,
        }
    )


def _question_counts(db: Session, set_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """How many questions passed the checks, per practice set."""
    rows = db.execute(
        select(QuestionRecord.set_id, func.count())
        .where(QuestionRecord.set_id.in_(set_ids), QuestionRecord.problems.is_(None))
        .group_by(QuestionRecord.set_id)
    )
    return {set_id: count for set_id, count in rows}


def _answered_counts(db: Session, set_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """How many questions have feedback on at least one answer, per interview round."""
    rows = db.execute(
        select(QuestionRecord.set_id, func.count(func.distinct(ResponseRecord.question_id)))
        .join(ResponseRecord, ResponseRecord.question_id == QuestionRecord.id)
        .where(QuestionRecord.set_id.in_(set_ids), ResponseRecord.status == FeedbackStatus.READY)
        .group_by(QuestionRecord.set_id)
    )
    return {set_id: count for set_id, count in rows}


def _last_ratings(db: Session, question_ids: list[uuid.UUID]) -> dict[uuid.UUID, Rating]:
    """The rating of each question's latest answer with feedback."""
    rows = db.execute(
        select(ResponseRecord.question_id, ResponseRecord.feedback)
        .where(
            ResponseRecord.question_id.in_(question_ids),
            ResponseRecord.status == FeedbackStatus.READY,
        )
        .order_by(ResponseRecord.created_at)
    )
    # Oldest first, so a later answer replaces an earlier one.
    return {question_id: Feedback.model_validate(feedback).rating for question_id, feedback in rows}


def _set_summary(record: PracticeSet, questions: int, answered: int) -> dict[str, Any]:
    last = record.attempts[-1] if record.attempts else None
    return {
        "id": record.id,
        "name": record.name,
        "status": record.status,
        "error": record.error,
        "count": record.count,
        "format": record.format,
        "origin": record.origin,
        "document_ids": [d.id for d in record.documents],
        "questions": questions,
        "last_score": Score(correct=last.correct, total=last.total) if last else None,
        "answered": answered,
        "created_at": record.created_at,
    }


def _question(record: QuestionRecord) -> AnyQuestion:
    return _QUESTION.validate_python(record.data)


def _question_outs(record: PracticeSet, ratings: dict[uuid.UUID, Rating]) -> list[QuestionOut]:
    documents = {d.id: d for d in record.documents}
    topic_names = {
        d.id: {t.id: t.name for t in TopicMap.model_validate(d.topics).topics}
        for d in record.documents
    }
    items: list[QuestionOut] = []
    for row in record.questions:
        if row.problems is not None:
            continue
        question, document = _question(row), documents[row.document_id]
        source = SourceOut.model_validate(
            {
                "document_id": document.id,
                "document_name": document.name,
                "unit": document.unit,
                "page": question.source.page,
                "quote": question.source.quote,
            }
        )
        flagged = row.flagged_at is not None
        if isinstance(question, InterviewQuestion):
            items.append(
                InterviewOut(
                    id=row.id,
                    kind=question.kind,
                    question=question.question,
                    key_points=list(question.key_points),
                    source=source,
                    flagged=flagged,
                    last_rating=ratings.get(row.id),
                )
            )
            continue
        names = topic_names[row.document_id]
        common: dict[str, Any] = {
            "id": row.id,
            "question": question.question,
            "explanation": question.explanation,
            "bloom": question.bloom,
            "topics": [names.get(topic_id, topic_id) for topic_id in question.topic_ids],
            "source": source,
            "flagged": flagged,
        }
        if isinstance(question, MultipleChoice):
            items.append(
                MultipleChoiceOut(**common, options=list(question.options), answer=question.answer)
            )
        else:
            items.append(TrueFalseOut(**common, answer=question.answer))
    return items
