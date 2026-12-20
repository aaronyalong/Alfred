"""What the API accepts and returns. The frontend's TypeScript types are generated from these."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StringConstraints,
    model_validator,
)
from pydantic_core import PydanticCustomError

from alfred.coding import Case, Compare, Difficulty, Pattern, Shape, Speed
from alfred.coding.review import CodeReview
from alfred.db.models import (
    DocumentStatus,
    FeedbackStatus,
    HelpStatus,
    ImportKind,
    ImportStatus,
    MockStatus,
    Outcome,
    SetFormat,
    SetOrigin,
    SetStatus,
    SpaceKind,
)
from alfred.imports import github_user, website_url
from alfred.ingest import SourceFormat, Unit
from alfred.mock import Role, Scorecard, Stage
from alfred.questions import Bloom, InterviewKind, Rating
from alfred.questions.interview import MAX_FOLLOW_UPS
from alfred.today import ReviewCounts, TopicStrength

MAX_QUESTIONS = 50

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpaceIn(_In):
    name: Name
    kind: SpaceKind = SpaceKind.COURSE


class SpaceSummary(BaseModel):
    id: uuid.UUID
    kind: SpaceKind
    name: str
    documents: int
    sets: int
    created_at: datetime


class DocumentOut(BaseModel):
    id: uuid.UUID
    name: str
    url: str | None  # where an imported document came from
    status: DocumentStatus
    error: str | None
    # Known once the document is ready.
    format: SourceFormat | None
    unit: Unit | None
    pages: int | None
    flagged_pages: int | None
    topics: int | None
    created_at: datetime


class PageOut(BaseModel):
    number: int
    text: str
    issues: list[str]


class DocumentPages(BaseModel):
    """The text extracted from a document, to check before generating questions from it."""

    id: uuid.UUID
    name: str
    unit: Unit
    pages: list[PageOut]


class Score(BaseModel):
    correct: int
    total: int


class SetSummary(BaseModel):
    id: uuid.UUID
    name: str
    status: SetStatus
    error: str | None
    count: int  # questions asked for
    format: SetFormat
    origin: SetOrigin  # a built-in bank, written by Claude on request, or a mix of those
    document_ids: list[uuid.UUID]  # what its questions were written from
    questions: int  # questions that passed the checks
    last_score: Score | None  # quizzes
    answered: int  # interview rounds: questions with feedback on at least one answer
    created_at: datetime


class ImportIn(_In):
    kind: ImportKind
    # As typed: "example.com", "@octocat" and profile links are accepted, and made exact.
    source: str = Field(min_length=1, max_length=2048)

    @model_validator(mode="after")
    def _exact_source(self) -> "ImportIn":
        normalize = website_url if self.kind is ImportKind.WEBSITE else github_user
        try:
            self.source = normalize(self.source)
        except ValueError as e:
            # A custom error, so the message reaches the user without a "Value error" prefix.
            raise PydanticCustomError("source", "{reason}", {"reason": str(e)}) from e
        return self


class ImportOut(BaseModel):
    id: uuid.UUID
    kind: ImportKind
    source: str
    status: ImportStatus
    error: str | None
    documents: int | None  # how many it found, once done
    skipped: list[str]  # what was left out, and why
    created_at: datetime


class ProblemOut(BaseModel):
    """A mock interview problem. Its brief is for the interviewer only and never sent."""

    id: str
    title: str
    prompt: str


class MockSummary(BaseModel):
    id: uuid.UUID
    problem_id: str
    title: str
    status: MockStatus
    stage: Stage
    answers: int  # the candidate's messages so far
    overall: Rating | None  # once scored
    created_at: datetime


class CodingSummary(BaseModel):
    id: uuid.UUID
    title: str
    pattern: Pattern
    pattern_label: str
    difficulty: Difficulty
    submissions: int
    solved: bool  # some submission passed every case and the speed test
    due_again: bool  # solved long enough ago to be worth solving again


class SpaceDetail(BaseModel):
    id: uuid.UUID
    kind: SpaceKind
    name: str
    documents: list[DocumentOut]
    sets: list[SetSummary]
    imports: list[ImportOut]
    problems: list[ProblemOut]  # drills only: mock interview problems
    mock_interviews: list[MockSummary]
    coding: list[CodingSummary]  # drills only: coding problems
    strengths: list[TopicStrength]  # drills only: per topic, how its questions stand
    review: ReviewCounts  # its quiz questions: how many there are, and how many are due


class MockIn(_In):
    problem_id: str = Field(min_length=1, max_length=100)


class MockTurnIn(_In):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    move_on: bool = False  # ask the interviewer to go to the next stage


class MockTurnOut(BaseModel):
    role: Role
    stage: Stage
    text: str


class MockDetail(MockSummary):
    space_id: uuid.UUID
    space_name: str
    error: str | None  # the last reply or scoring that failed; it can be tried again
    cost_usd: float | None
    turns: list[MockTurnOut]
    scorecard: Scorecard | None


class SubmissionOut(BaseModel):
    id: uuid.UUID
    outcome: Outcome
    passed: int
    total: int
    # Alfred's review of the code: None until the candidate asks for one.
    review_status: HelpStatus | None
    review: CodeReview | None  # once review_status is ready
    review_error: str | None
    created_at: datetime


class CodingDetail(CodingSummary):
    """Everything the browser needs to run the candidate's code: the hidden tests and the
    reference solution too. The code runs on the candidate's own machine, for their own
    practice, so hiding them from the page would protect nothing."""

    space_id: uuid.UUID
    space_name: str
    function: str
    statement: str
    starter: str
    solution: str
    complexity: str
    hints: list[str]
    compare: Compare
    params: list[Shape]  # which arguments are linked lists or trees; empty: none
    returns: Shape
    examples: list[Case]
    tests: list[Case]
    speed: Speed | None  # run after every case passes: one large input, timed
    last_code: str | None  # the latest submission's code
    history: list[SubmissionOut]  # newest first


MAX_CODE = 20_000


class SubmissionIn(_In):
    code: str = Field(min_length=1, max_length=MAX_CODE)
    outcome: Outcome
    passed: int = Field(ge=0)
    total: int = Field(ge=1)

    @model_validator(mode="after")
    def _consistent(self) -> "SubmissionIn":
        if self.passed > self.total:
            raise PydanticCustomError("passed", "passed can't be more than total")
        if (self.outcome is Outcome.PASSED) != (self.passed == self.total):
            raise PydanticCustomError("outcome", "passed means every case passed")
        return self


class SetIn(_In):
    document_ids: list[uuid.UUID] = Field(min_length=1)
    count: int = Field(default=10, ge=1, le=MAX_QUESTIONS)
    format: SetFormat = SetFormat.MIXED
    name: Name | None = None


class MixIn(_In):
    count: int = Field(default=10, ge=1, le=MAX_QUESTIONS)


class SourceOut(BaseModel):
    document_id: uuid.UUID
    document_name: str
    unit: Unit
    page: int
    quote: str


class _QuestionOut(BaseModel):
    id: uuid.UUID
    question: str
    explanation: str
    bloom: Bloom
    topics: list[str]  # topic names
    source: SourceOut
    flagged: bool


class MultipleChoiceOut(_QuestionOut):
    type: Literal["multiple_choice"] = "multiple_choice"
    options: list[str]
    answer: int  # index into options


class TrueFalseOut(_QuestionOut):
    type: Literal["true_false"] = "true_false"
    answer: bool


class InterviewOut(BaseModel):
    """An open question about the candidate's own work. The key points are what a strong
    answer covers; the page shows them after an answer, never before."""

    type: Literal["interview"] = "interview"
    id: uuid.UUID
    kind: InterviewKind
    question: str
    key_points: list[str]
    source: SourceOut
    flagged: bool
    # The rating of the latest answer with feedback, so a retake shows what to beat.
    last_rating: Rating | None


QuestionOut = Annotated[
    MultipleChoiceOut | TrueFalseOut | InterviewOut, Field(discriminator="type")
]


class SetDetail(SetSummary):
    space_id: uuid.UUID
    space_kind: SpaceKind  # the frontend links back to the space's page, which differs by kind
    space_name: str
    # Empty until the set is ready. Answers are included: this is practice, not an exam.
    items: list[QuestionOut]


class AnswerIn(_In):
    question_id: uuid.UUID
    # An option index, true/false, or null for a skipped question. Strict, so that 1 and true
    # are never confused.
    answer: StrictInt | StrictBool | None


class AttemptIn(_In):
    answers: list[AnswerIn]


class AnswerOut(BaseModel):
    question_id: uuid.UUID
    given: int | bool | None
    correct: bool


class AttemptOut(BaseModel):
    id: uuid.UUID
    correct: int
    total: int
    answers: list[AnswerOut]


class ResponseIn(_In):
    # About ten minutes of speaking is plenty for one answer.
    text: str = Field(min_length=1, max_length=8000)
    # How many follow-up questions the interviewer may ask before giving feedback.
    follow_ups: int = Field(default=0, ge=0, le=MAX_FOLLOW_UPS)


class ReplyIn(_In):
    text: str = Field(min_length=1, max_length=8000)


class FollowUpOut(BaseModel):
    question: str
    answer: str | None  # None: waiting for the candidate


class FeedbackOut(BaseModel):
    rating: Rating
    covered: list[bool]  # one per key point of the question
    went_well: list[str]
    to_improve: list[str]
    stronger_answer: str | None
    notes: list[str]


class ResponseOut(BaseModel):
    id: uuid.UUID
    question_id: uuid.UUID
    text: str
    follow_ups: list[FollowUpOut]  # asked so far; with status asked, the last has no answer
    depth: int  # how many may be asked in all
    status: FeedbackStatus
    error: str | None
    feedback: FeedbackOut | None  # once status is ready
    created_at: datetime


class FlagIn(_In):
    flagged: bool


class AskIn(_In):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AskSourceOut(BaseModel):
    document_name: str
    unit: Unit
    page: int
    quote: str


class AskOut(BaseModel):
    """A question to Alfred about a practice question, and its answer once ready."""

    id: uuid.UUID
    question_id: uuid.UUID
    text: str
    status: HelpStatus
    error: str | None
    answer: str | None
    source: AskSourceOut | None  # where the material says it, when it does
    notes: list[str]
    created_at: datetime
