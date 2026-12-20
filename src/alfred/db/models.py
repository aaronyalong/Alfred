"""Database tables for the web app.

Parsed documents and questions are stored as JSON, in the same Pydantic formats the
command line uses (`ingest.Document`, `questions.TopicMap`, `questions.Question`), so the
library code works on them unchanged. Status columns hold plain strings, not database enum
types, which are painful to change later.
"""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Table,
    Text,
    TypeDecorator,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from alfred.mock import Role, Stage


class SpaceKind(StrEnum):
    """What a study space is for. Each kind gets its own pages and question prompts."""

    COURSE = "course"  # course files: slides, PDFs, notes
    PERSONAL = "personal"  # "About you": a resume and project write-ups, for interviews
    # Interview prep topics (AI engineering, system design, ...). Built in, not uploaded: notes
    # and question banks written in alfred/drills/tracks, loaded by `alfred drills`.
    DRILLS = "drills"


class DocumentStatus(StrEnum):
    QUEUED = "queued"
    PARSING = "parsing"
    READY = "ready"
    FAILED = "failed"


class SetStatus(StrEnum):
    QUEUED = "queued"
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class SetFormat(StrEnum):
    MIXED = "mixed"
    MULTIPLE_CHOICE = "multiple_choice"
    TRUE_FALSE = "true_false"
    INTERVIEW = "interview"  # open questions about the candidate's own work


class SetOrigin(StrEnum):
    """Who wrote a set's questions."""

    GENERATED = "generated"  # Claude, through the API, when the set was asked for
    BANK = "bank"  # a built-in question bank: written and checked ahead of time, free to use
    # Copied from the space's other sets, missed questions first (alfred.mix). Free.
    MIX = "mix"


class FeedbackStatus(StrEnum):
    QUEUED = "queued"
    READING = "reading"
    ASKED = "asked"  # the interviewer asked a follow-up and waits for the reply
    READY = "ready"
    FAILED = "failed"


class ImportKind(StrEnum):
    WEBSITE = "website"  # a site's pages and the PDFs it links to
    GITHUB = "github"  # the READMEs of an account's public repositories


class ImportStatus(StrEnum):
    QUEUED = "queued"
    FETCHING = "fetching"
    DONE = "done"  # its documents exist; each is read by its own job
    FAILED = "failed"


class JobKind(StrEnum):
    INGEST_DOCUMENT = "ingest_document"
    GENERATE_SET = "generate_set"
    IMPORT_SOURCES = "import_sources"
    GIVE_FEEDBACK = "give_feedback"
    MOCK_REPLY = "mock_reply"  # the interviewer's next message in a mock interview
    MOCK_SCORE = "mock_score"  # the scorecard at its end
    REVIEW_CODE = "review_code"  # Alfred's review of a coding submission
    ANSWER_ASK = "answer_ask"  # Alfred's answer to a question about a practice question


class MockStatus(StrEnum):
    WAITING = "waiting"  # for the candidate's next message
    THINKING = "thinking"  # the interviewer is writing a reply
    SCORING = "scoring"  # over; the scorecard is being written
    DONE = "done"


class HelpStatus(StrEnum):
    """Where something Alfred was asked for stands: a code review, or an answer."""

    QUEUED = "queued"
    WORKING = "working"
    READY = "ready"
    FAILED = "failed"


class SessionStatus(StrEnum):
    UNDER_WAY = "under_way"
    DONE = "done"


class Outcome(StrEnum):
    """How a coding submission went, as the browser that ran it reported."""

    PASSED = "passed"  # every case
    FAILED = "failed"  # some case gave a wrong answer or raised
    ERROR = "error"  # the code didn't load: a syntax error, or no such function
    TIMEOUT = "timeout"  # stopped for running too long


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class UTCDateTime(TypeDecorator[datetime]):
    """Timestamps are always timezone-aware UTC, also on SQLite, which drops the zone."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("timestamps must be timezone-aware")
        return value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


def now() -> datetime:
    return datetime.now(UTC)


def _status(enum: type[StrEnum]) -> Enum:
    # Stored as the enum's value in a VARCHAR column.
    return Enum(enum, native_enum=False, length=20, values_callable=lambda e: [m.value for m in e])


# none_as_null: Python's None is stored as SQL NULL, not as the JSON value `null`, so that
# "IS NULL" finds it.
_Json = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UTCDateTime, dict[str, Any]: _Json, list[str]: _Json}  # noqa: RUF012


class Space(Base):
    """A place to study: its documents, the practice sets made from them, and their attempts.
    A course is one kind; the interview-prep kinds share the same tables."""

    __tablename__ = "spaces"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[SpaceKind] = mapped_column(
        _status(SpaceKind), default=SpaceKind.COURSE, server_default=SpaceKind.COURSE.value
    )
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=now)

    documents: Mapped[list["DocumentRecord"]] = relationship(
        back_populates="space", cascade="all, delete-orphan", order_by="DocumentRecord.created_at"
    )
    sets: Mapped[list["PracticeSet"]] = relationship(
        back_populates="space", cascade="all, delete-orphan", order_by="PracticeSet.created_at"
    )
    imports: Mapped[list["ImportRecord"]] = relationship(
        cascade="all, delete-orphan", order_by="ImportRecord.created_at"
    )
    # Drills only: the track's mock interview problems (mock.Problem), from interviews.toml.
    problems: Mapped[list[dict[str, Any]] | None] = mapped_column(_Json)
    mock_interviews: Mapped[list["MockInterview"]] = relationship(
        back_populates="space", cascade="all, delete-orphan", order_by="MockInterview.created_at"
    )
    # Drills only: the track's coding problems, from its coding/ folder.
    coding_problems: Mapped[list["CodingProblemRecord"]] = relationship(
        back_populates="space",
        cascade="all, delete-orphan",
        order_by="CodingProblemRecord.position",
    )


class DocumentRecord(Base):
    """An uploaded file. `content` and `topics` are filled in by the worker."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("spaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))  # the file name, or an imported page's title
    url: Mapped[str | None] = mapped_column(String(2048))  # where an imported one came from
    status: Mapped[DocumentStatus] = mapped_column(
        _status(DocumentStatus), default=DocumentStatus.QUEUED
    )
    error: Mapped[str | None] = mapped_column(Text)  # shown to the user when status is failed
    # Large, and not needed to list documents, so they are loaded only when read.
    content: Mapped[dict[str, Any] | None] = mapped_column(deferred=True)  # an ingest.Document
    topics: Mapped[dict[str, Any] | None] = mapped_column(deferred=True)  # a questions.TopicMap
    # A summary of `content` and `topics`, for listing documents without loading them.
    format: Mapped[str | None] = mapped_column(String(10))
    unit: Mapped[str | None] = mapped_column(String(10))
    pages: Mapped[int | None]
    flagged_pages: Mapped[int | None]  # pages with extraction warnings
    topic_count: Mapped[int | None]
    cost_usd: Mapped[float | None]  # what reading it cost in model calls
    created_at: Mapped[datetime] = mapped_column(default=now)

    space: Mapped[Space] = relationship(back_populates="documents")


class ImportRecord(Base):
    """A request to fetch a person's material from the web, and what it found.

    The worker turns each page, PDF or README it finds into a DocumentRecord, which is then
    read like an upload.
    """

    __tablename__ = "imports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("spaces.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[ImportKind] = mapped_column(_status(ImportKind))
    source: Mapped[str] = mapped_column(String(2048))  # a web address or a GitHub username
    status: Mapped[ImportStatus] = mapped_column(_status(ImportStatus), default=ImportStatus.QUEUED)
    error: Mapped[str | None] = mapped_column(Text)
    documents: Mapped[int | None]  # how many documents it created
    skipped: Mapped[list[str] | None]  # what was left out, and why
    created_at: Mapped[datetime] = mapped_column(default=now)


set_documents = Table(
    "practice_set_documents",
    Base.metadata,
    Column("set_id", ForeignKey("practice_sets.id", ondelete="CASCADE"), primary_key=True),
    Column("document_id", ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True),
)


class PracticeSet(Base):
    """A request for questions from some of a space's documents, and its result."""

    __tablename__ = "practice_sets"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("spaces.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[SetStatus] = mapped_column(_status(SetStatus), default=SetStatus.QUEUED)
    error: Mapped[str | None] = mapped_column(Text)
    count: Mapped[int]  # questions asked for; fewer may pass the checks
    format: Mapped[SetFormat] = mapped_column(_status(SetFormat))
    origin: Mapped[SetOrigin] = mapped_column(
        _status(SetOrigin), default=SetOrigin.GENERATED, server_default=SetOrigin.GENERATED.value
    )
    cost_usd: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(default=now)

    space: Mapped[Space] = relationship(back_populates="sets")
    documents: Mapped[list[DocumentRecord]] = relationship(
        secondary=set_documents, order_by="DocumentRecord.created_at"
    )
    questions: Mapped[list["QuestionRecord"]] = relationship(
        back_populates="set", cascade="all, delete-orphan", order_by="QuestionRecord.position"
    )
    attempts: Mapped[list["Attempt"]] = relationship(
        back_populates="set", cascade="all, delete-orphan", order_by="Attempt.created_at"
    )


class QuestionRecord(Base):
    __tablename__ = "questions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sets.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    position: Mapped[int]
    data: Mapped[dict[str, Any]]  # a questions.AnyQuestion
    # Why the code checks rejected it. Rejected questions are kept for review, never shown.
    problems: Mapped[list[str] | None]
    flagged_at: Mapped[datetime | None]  # the student reported a problem with it
    # In a mixed set, the question this is a copy of: answers to either are one history.
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("questions.id", ondelete="SET NULL")
    )

    set: Mapped[PracticeSet] = relationship(back_populates="questions")
    document: Mapped[DocumentRecord] = relationship()


class ResponseRecord(Base):
    """A typed answer to an interview question, the follow-ups the interviewer asked about
    it, and the feedback the worker gives at the end.

    Interview questions are answered one at a time, each read by a model call, so unlike
    quiz answers they are not graded together in an Attempt.
    """

    __tablename__ = "responses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    # How many follow-up questions the interviewer may ask before the feedback.
    depth: Mapped[int] = mapped_column(default=0, server_default="0")
    # Each a questions.FollowUp, in order. Only the last can be waiting for its answer.
    follow_ups: Mapped[list[dict[str, Any]]] = mapped_column(
        _Json, default=list, server_default="[]"
    )
    status: Mapped[FeedbackStatus] = mapped_column(
        _status(FeedbackStatus), default=FeedbackStatus.QUEUED
    )
    error: Mapped[str | None] = mapped_column(Text)
    feedback: Mapped[dict[str, Any] | None]  # a questions.Feedback
    cost_usd: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(default=now)

    question: Mapped[QuestionRecord] = relationship()


class Attempt(Base):
    """One run through a practice set, graded by the server."""

    __tablename__ = "attempts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    set_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sets.id", ondelete="CASCADE"), index=True
    )
    correct: Mapped[int]
    total: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=now)

    set: Mapped[PracticeSet] = relationship(back_populates="attempts")
    answers: Mapped[list["Answer"]] = relationship(cascade="all, delete-orphan")


class Answer(Base):
    __tablename__ = "answers"

    attempt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("attempts.id", ondelete="CASCADE"), primary_key=True
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True
    )
    # An option index, true/false, or null when the question was skipped.
    given: Mapped[int | bool | None] = mapped_column(_Json)
    correct: Mapped[bool]


class MockInterview(Base):
    """A mock system design interview: a chat with the interviewer, then a scorecard."""

    __tablename__ = "mock_interviews"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    space_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("spaces.id", ondelete="CASCADE"), index=True
    )
    # A mock.Problem, as it was when the interview started: editing the file later doesn't
    # change an interview under way.
    problem: Mapped[dict[str, Any]]
    stage: Mapped[Stage] = mapped_column(_status(Stage))
    status: Mapped[MockStatus] = mapped_column(_status(MockStatus))
    error: Mapped[str | None] = mapped_column(Text)  # the last reply or scoring that failed
    scorecard: Mapped[dict[str, Any] | None]  # a mock.Scorecard
    cost_usd: Mapped[float | None]  # None once a call ran on a model with no known price
    created_at: Mapped[datetime] = mapped_column(default=now)

    space: Mapped[Space] = relationship(back_populates="mock_interviews")
    turns: Mapped[list["MockTurn"]] = relationship(
        cascade="all, delete-orphan", order_by="MockTurn.position"
    )


class MockTurn(Base):
    __tablename__ = "mock_turns"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    interview_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mock_interviews.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    role: Mapped[Role] = mapped_column(_status(Role))
    stage: Mapped[Stage] = mapped_column(_status(Stage))
    text: Mapped[str] = mapped_column(Text)
    move_on: Mapped[bool] = mapped_column(default=False)  # the candidate asked for the next stage
    created_at: Mapped[datetime] = mapped_column(default=now)


class CodingProblemRecord(Base):
    """A coding problem from a track's files (a coding.CodingProblem), kept as JSON."""

    __tablename__ = "coding_problems"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)  # derived from track and problem id
    space_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("spaces.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    data: Mapped[dict[str, Any]]

    space: Mapped[Space] = relationship(back_populates="coding_problems")
    submissions: Mapped[list["CodeSubmission"]] = relationship(
        cascade="all, delete-orphan", order_by="CodeSubmission.created_at"
    )


class CodeSubmission(Base):
    """Code the candidate ran against every case, and the result. The code runs in their
    browser, so the result is what the browser reported."""

    __tablename__ = "code_submissions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    problem_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("coding_problems.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(Text)
    outcome: Mapped[Outcome] = mapped_column(_status(Outcome))
    passed: Mapped[int]  # cases passed
    total: Mapped[int]
    # Alfred's review, when the candidate asked for one: a coding.review.CodeReview.
    review_status: Mapped[HelpStatus | None] = mapped_column(_status(HelpStatus))
    review: Mapped[dict[str, Any] | None]
    review_error: Mapped[str | None] = mapped_column(Text)
    review_cost_usd: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Ask(Base):
    """Something the student asked Alfred about a practice question, and the answer."""

    __tablename__ = "asks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[HelpStatus] = mapped_column(_status(HelpStatus), default=HelpStatus.QUEUED)
    error: Mapped[str | None] = mapped_column(Text)
    answer: Mapped[dict[str, Any] | None]  # a questions.ask.Answer
    cost_usd: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(default=now)

    question: Mapped[QuestionRecord] = relationship()


class FullInterview(Base):
    """A timed interview in parts: coding, system design, then questions about the
    candidate's own work. It owns no results: each part points at the problem, mock
    interview or round it used, and the report reads what was done there in its time."""

    __tablename__ = "full_interviews"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    status: Mapped[SessionStatus] = mapped_column(
        _status(SessionStatus), default=SessionStatus.UNDER_WAY
    )
    parts: Mapped[list[dict[str, Any]]] = mapped_column(_Json)  # each a full.Part
    created_at: Mapped[datetime] = mapped_column(default=now)


class Job(Base):
    """The work queue: one row per background task. See jobs.py for how rows are claimed."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[JobKind] = mapped_column(_status(JobKind))
    target_id: Mapped[uuid.UUID]  # the document, practice set, import or response to work on
    status: Mapped[JobStatus] = mapped_column(
        _status(JobStatus), default=JobStatus.QUEUED, index=True
    )
    attempts: Mapped[int] = mapped_column(default=0)
    # While running: when another worker may take over, in case this one died.
    locked_until: Mapped[datetime | None]
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=now)
    finished_at: Mapped[datetime | None]
