"""The question format: what generation produces and what checks, the UI and scoring use.

Every question cites the page and an exact quote it was written from, so a student can find
the source and code can check that the quote is really there.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from alfred.ingest import Unit


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Bloom(StrEnum):
    """Difficulty, as three bands of Bloom's taxonomy. The full six levels can't be labeled
    consistently, even by people, so they couldn't be evaluated either."""

    REMEMBER = "remember"
    UNDERSTAND_APPLY = "understand_apply"
    ANALYZE_EVALUATE = "analyze_evaluate"


class Topic(_Frozen):
    id: str  # short slug, used to tag questions and to track mistakes per topic
    name: str
    pages: tuple[int, ...]


class TopicMap(_Frozen):
    """A fixed list of topics per document, so questions are tagged consistently."""

    document_sha256: str
    topics: tuple[Topic, ...]


class Source(_Frozen):
    page: int  # the Document's 1-based page, slide or section number
    quote: str  # copied exactly from that page's text


class _Question(_Frozen):
    question: str
    explanation: str  # why the answer is right, grounded in the source
    bloom: Bloom
    topic_ids: tuple[str, ...]
    source: Source


class MultipleChoice(_Question):
    type: Literal["multiple_choice"] = "multiple_choice"
    options: tuple[str, ...]
    answer: int  # index into options


class TrueFalse(_Question):
    type: Literal["true_false"] = "true_false"
    answer: bool


Question = Annotated[MultipleChoice | TrueFalse, Field(discriminator="type")]


class InterviewKind(StrEnum):
    """What an interview question about the candidate's own work asks for."""

    WALKTHROUGH = "walkthrough"  # "Walk me through how X works"
    DECISION = "decision"  # why X and not the alternative
    TRADEOFF = "tradeoff"  # what a choice cost, its limits, what you'd change
    NUMBERS = "numbers"  # how a result on the page was measured or achieved
    ROLE = "role"  # on a team project, what was yours
    BEHAVIORAL = "behavioral"  # "Tell me about a time...", built on a real item


class InterviewQuestion(_Frozen):
    """An open question about the candidate's own material, answered in their own words.

    There is no answer key: `key_points` are what a strong answer covers, taken from the
    material, and an answer is graded against them.
    """

    type: Literal["interview"] = "interview"
    kind: InterviewKind
    question: str
    key_points: tuple[str, ...]
    source: Source  # in the document stored with the question


# Every kind of question a practice set can hold.
AnyQuestion = Annotated[MultipleChoice | TrueFalse | InterviewQuestion, Field(discriminator="type")]


class Rating(StrEnum):
    STRONG = "strong"  # clear, specific, covers the key points, owns the decisions
    SOLID = "solid"  # right, but thin, vague or missing a point
    NEEDS_WORK = "needs_work"  # wrong, off the question, or too vague to judge


class Feedback(_Frozen):
    """An interviewer's read of one answer."""

    rating: Rating
    covered: tuple[bool, ...]  # one per key point of the question, in order
    went_well: tuple[str, ...]
    to_improve: tuple[str, ...]
    # The answer as it could be said, from the candidate's own facts only. None when the
    # draft used a fact that couldn't be traced to them (see interview.py).
    stronger_answer: str | None
    notes: tuple[str, ...] = ()  # about the feedback itself, shown to the candidate


class FollowUp(_Frozen):
    """A question the interviewer asked after an answer, to dig one level deeper, and the
    candidate's reply to it."""

    question: str
    answer: str | None = None  # None while the candidate hasn't replied


class Rejected(_Frozen):
    question: Question
    problems: tuple[str, ...]


class QuestionSet(_Frozen):
    source_name: str
    document_sha256: str
    unit: Unit  # what source.page counts: pages, slides or sections
    model: str
    topics: TopicMap
    questions: tuple[Question, ...]  # passed every check
    rejected: tuple[Rejected, ...] = ()  # kept for review, and for regeneration later
    warnings: tuple[str, ...] = ()  # about the set as a whole, e.g. true/false balance
