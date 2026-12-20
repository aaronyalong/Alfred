"""The background worker: runs the jobs that the API queues.

Parsing a file and writing questions take too long for a web request (seconds to minutes,
most of it waiting on model calls), so the API only records what to do and this process
does it. No database transaction is held open while a model call runs.
"""

import logging
import signal
import sys
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from alfred import jobs, uploads
from alfred.coding import CodingProblem
from alfred.coding.review import Reviewer
from alfred.config import get_settings
from alfred.db.models import (
    Ask,
    CodeSubmission,
    CodingProblemRecord,
    DocumentRecord,
    DocumentStatus,
    FeedbackStatus,
    HelpStatus,
    ImportKind,
    ImportRecord,
    ImportStatus,
    JobKind,
    MockInterview,
    MockStatus,
    MockTurn,
    PracticeSet,
    QuestionRecord,
    ResponseRecord,
    SetFormat,
    SetStatus,
)
from alfred.db.session import Sessions
from alfred.imports import Fetcher, FetchError, read_github, read_website
from alfred.ingest import Document, Engine, IngestError, ingest
from alfred.ingest.vision import VisionReader
from alfred.llm import Usage, default_cache
from alfred.mock import Problem, Role, Turn
from alfred.mock.interviewer import MockInterviewer
from alfred.questions import AnyQuestion, FollowUp, InterviewQuestion, TopicMap
from alfred.questions.ask import Answer, Exchange, Tutor
from alfred.questions.generate import TRUE_FALSE_SHARE, GenerationError, Generator
from alfred.questions.interview import Interviewer

log = logging.getLogger(__name__)

_UNEXPECTED = "Something went wrong on our side. Please try again."
_GAVE_UP = "Processing kept failing, so it was stopped. Please try again."
_TRUE_FALSE_SHARES = {
    SetFormat.MIXED: TRUE_FALSE_SHARE,
    SetFormat.MULTIPLE_CHOICE: 0.0,
    SetFormat.TRUE_FALSE: 1.0,
}


_ANY_QUESTION: TypeAdapter[AnyQuestion] = TypeAdapter(AnyQuestion)

# A ready document: its id, its parsed content and its topic map.
_Source = tuple[uuid.UUID, Document, TopicMap]
# Questions to store: the document each cites, the question, and why it was rejected (or None).
_Rows = list[tuple[uuid.UUID, dict[str, Any], list[str] | None]]
Cost = float | None
# How many questions already asked on a document the generator sees, newest first: enough
# to steer it to new ground, few enough to keep the request small.
_ASKED_LIMIT = 60


class JobFailed(Exception):
    """The job can't succeed. The message is shown to the user as-is."""


def _vision_reader() -> VisionReader:
    return VisionReader(cache=default_cache("vision"))


def _grader() -> Interviewer:
    """Reads interview answers: on a cheaper model than the one that writes the questions."""
    return Interviewer(model=get_settings().alfred_feedback_model)


@dataclass(frozen=True)
class Worker:
    sessions: Sessions
    upload_dir: Path
    engine: Engine = Engine.VISION
    make_vision: Callable[[], VisionReader] = _vision_reader
    make_generator: Callable[[], Generator] = Generator
    make_fetcher: Callable[[], Fetcher] = Fetcher
    make_interviewer: Callable[[], Interviewer] = Interviewer
    make_grader: Callable[[], Interviewer] = _grader
    make_mock: Callable[[], MockInterviewer] = MockInterviewer
    make_reviewer: Callable[[], Reviewer] = Reviewer
    make_tutor: Callable[[], Tutor] = Tutor

    def run_forever(self, *, poll_seconds: float = 2.0) -> None:
        # On `docker stop`, exit like on Ctrl-C, so the job in progress is put back.
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        log.info("worker started")
        while True:
            if not self.run_next():
                time.sleep(poll_seconds)

    def run_next(self) -> bool:
        """Run one waiting job to the end. Returns False when there was none."""
        with self.sessions.begin() as session:
            job = jobs.claim(session)
            if job is None:
                return False
            job_id, kind, target_id, attempts = job.id, job.kind, job.target_id, job.attempts

        run, fail = {
            JobKind.INGEST_DOCUMENT: (self._ingest_document, self._fail_document),
            JobKind.GENERATE_SET: (self._generate_set, self._fail_set),
            JobKind.IMPORT_SOURCES: (self._import_sources, self._fail_import),
            JobKind.GIVE_FEEDBACK: (self._give_feedback, self._fail_feedback),
            JobKind.MOCK_REPLY: (self._mock_reply, self._fail_mock),
            JobKind.MOCK_SCORE: (self._mock_score, self._fail_mock),
            JobKind.REVIEW_CODE: (self._review_code, self._fail_review),
            JobKind.ANSWER_ASK: (self._answer_ask, self._fail_ask),
        }[kind]
        error = None
        try:
            if attempts > jobs.MAX_ATTEMPTS:
                raise JobFailed(_GAVE_UP)
            run(target_id)
        except JobFailed as e:
            error = str(e)
        except Exception:
            log.exception("%s job %s failed", kind, job_id)
            error = _UNEXPECTED
        except BaseException:  # shutting down: leave the job for the next worker
            with self.sessions.begin() as session:
                jobs.release(session, job_id)
            raise

        if error:
            fail(target_id, error)
        with self.sessions.begin() as session:
            jobs.finish(session, job_id, error=error)
        log.info("%s job %s %s", kind, job_id, "failed" if error else "done")
        return True

    # --- Reading an uploaded file -----------------------------------------------------------

    def _ingest_document(self, document_id: uuid.UUID) -> None:
        with self.sessions.begin() as session:
            record = session.get(DocumentRecord, document_id)
            if record is None:  # deleted while it waited
                return
            record.status = DocumentStatus.PARSING
            path = uploads.upload_path(self.upload_dir, record.id, record.name)

        vision = self.make_vision() if self.engine is Engine.VISION else None
        generator = self.make_generator()
        try:
            document = ingest(path, engine=self.engine, vision=vision)
            if not any(page.text for page in document.pages):
                raise JobFailed("No text could be read from this file.")
            topics = generator.topic_map(document)
        except (IngestError, GenerationError) as e:
            raise JobFailed(str(e)) from e

        with self.sessions.begin() as session:
            record = session.get(DocumentRecord, document_id)
            if record is None:
                return
            record.content = document.model_dump(mode="json")
            record.topics = topics.model_dump(mode="json")
            record.format, record.unit = document.format.value, document.unit.value
            record.pages = len(document.pages)
            record.flagged_pages = sum(bool(page.issues) for page in document.pages)
            record.topic_count = len(topics.topics)
            record.cost_usd = _cost(generator.usage, *([vision.usage] if vision else []))
            record.status = DocumentStatus.READY
        # Only the extracted text is kept; the original is not needed again.
        uploads.discard(self.upload_dir, document_id)

    def _fail_document(self, document_id: uuid.UUID, error: str) -> None:
        with self.sessions.begin() as session:
            if record := session.get(DocumentRecord, document_id):
                record.status, record.error = DocumentStatus.FAILED, error
        uploads.discard(self.upload_dir, document_id)

    # --- Importing from the web -------------------------------------------------------------

    def _import_sources(self, import_id: uuid.UUID) -> None:
        with self.sessions.begin() as session:
            record = session.get(ImportRecord, import_id)
            if record is None:  # its space was deleted while it waited
                return
            record.status = ImportStatus.FETCHING
            kind, source = record.kind, record.source

        read = read_website if kind is ImportKind.WEBSITE else read_github
        try:
            collected = read(source, self.make_fetcher())
        except FetchError as e:
            raise JobFailed(str(e)) from e
        if not collected.sources:
            raise JobFailed(f"Nothing to read was found at {source}.")

        with self.sessions.begin() as session:
            record = session.get(ImportRecord, import_id)
            if record is None:
                return
            known = set(
                session.scalars(
                    select(DocumentRecord.url).where(DocumentRecord.space_id == record.space_id)
                )
            )
            new = [s for s in collected.sources if s.url not in known]
            skipped = list(collected.skipped)
            if repeats := len(collected.sources) - len(new):
                skipped.append(f"{repeats} already imported")
            # Each becomes a document waiting to be read, exactly like an upload.
            for item in new:
                document = DocumentRecord(
                    space_id=record.space_id, name=uploads.safe_name(item.name), url=item.url
                )
                session.add(document)
                session.flush()  # assigns the id that names its folder
                path = uploads.upload_path(self.upload_dir, document.id, document.name)
                path.parent.mkdir(parents=True)
                path.write_bytes(item.content)
                jobs.enqueue(session, JobKind.INGEST_DOCUMENT, document.id)
            record.documents, record.skipped = len(new), skipped
            record.status = ImportStatus.DONE

    def _fail_import(self, import_id: uuid.UUID, error: str) -> None:
        with self.sessions.begin() as session:
            if record := session.get(ImportRecord, import_id):
                record.status, record.error = ImportStatus.FAILED, error

    # --- Writing a practice set -------------------------------------------------------------

    def _generate_set(self, set_id: uuid.UUID) -> None:
        with self.sessions.begin() as session:
            record = session.get(PracticeSet, set_id)
            if record is None:
                return
            record.status = SetStatus.GENERATING
            count, set_format = record.count, record.format
            sources = [
                (d.id, Document.model_validate(d.content), TopicMap.model_validate(d.topics))
                for d in record.documents
                if d.status is DocumentStatus.READY
            ]
            asked = {document_id: _asked(session, document_id) for document_id, _, _ in sources}
        if not sources:
            raise JobFailed("None of the chosen documents is ready.")

        try:
            if set_format is SetFormat.INTERVIEW:
                rows, cost = self._write_interview(sources, count)
            else:
                share = _TRUE_FALSE_SHARES[set_format]
                rows, cost = self._write_quiz(sources, count, share, asked)
        except GenerationError as e:
            raise JobFailed(str(e)) from e
        if all(problems is not None for _, _, problems in rows):
            raise JobFailed("None of the questions passed the quality checks. Please try again.")

        with self.sessions.begin() as session:
            record = session.get(PracticeSet, set_id)
            if record is None:
                return
            record.questions = [
                QuestionRecord(document_id=document_id, position=n, data=data, problems=problems)
                for n, (document_id, data, problems) in enumerate(rows)
            ]
            record.cost_usd = cost
            record.status = SetStatus.READY

    def _write_quiz(
        self,
        sources: list[_Source],
        count: int,
        share: float,
        asked: dict[uuid.UUID, list[str]],
    ) -> tuple[_Rows, Cost]:
        """Quiz questions, document by document, in proportion to each one's size, steered away
        from the questions already asked on each."""
        generator = self.make_generator()
        shares = allocate(count, [sum(bool(p.text) for p in doc.pages) for _, doc, _ in sources])
        rows: _Rows = []
        for (document_id, document, topics), n in zip(sources, shares, strict=True):
            if n:
                questions = generator.generate(
                    document,
                    count=n,
                    true_false_share=share,
                    topics=topics,
                    asked=asked[document_id],
                )
                rows += [
                    (document_id, q.model_dump(mode="json"), None) for q in questions.questions
                ]
                rows += [
                    (document_id, r.question.model_dump(mode="json"), list(r.problems))
                    for r in questions.rejected
                ]
        return rows, _cost(generator.usage)

    def _write_interview(self, sources: list[_Source], count: int) -> tuple[_Rows, Cost]:
        """Interview questions, written over all the documents at once."""
        interviewer = self.make_interviewer()
        drafted = interviewer.write([document for _, document, _ in sources], count=count)
        rows: _Rows = [
            (sources[d.document][0], d.question.model_dump(mode="json"), list(d.problems) or None)
            for d in drafted
        ]
        return rows, _cost(interviewer.usage)

    def _fail_set(self, set_id: uuid.UUID, error: str) -> None:
        with self.sessions.begin() as session:
            if record := session.get(PracticeSet, set_id):
                record.status, record.error = SetStatus.FAILED, error

    # --- Feedback on an interview answer ----------------------------------------------------

    def _give_feedback(self, response_id: uuid.UUID) -> None:
        """The interviewer's next move on an answer: a follow-up question while it may ask
        one and has one worth asking, then the feedback."""
        with self.sessions.begin() as session:
            record = session.get(ResponseRecord, response_id)
            if record is None:
                return
            record.status = FeedbackStatus.READING
            question = _ANY_QUESTION.validate_python(record.question.data)
            document = Document.model_validate(record.question.document.content)
            answer, depth = record.text, record.depth
            follow_ups = [FollowUp.model_validate(asked) for asked in record.follow_ups]
        if not isinstance(question, InterviewQuestion):
            raise JobFailed("Only interview questions get feedback.")

        grader = self.make_grader()
        ask, feedback = None, None
        try:
            if len(follow_ups) < depth:
                ask = grader.follow_up(question, answer, document, follow_ups)
            if ask is None:
                feedback = grader.feedback(question, answer, document, follow_ups)
        except GenerationError as e:
            raise JobFailed(str(e)) from e

        with self.sessions.begin() as session:
            record = session.get(ResponseRecord, response_id)
            if record is None:
                return
            # One total for the whole exchange: the first call starts it.
            spent = record.cost_usd if follow_ups else 0.0
            record.cost_usd = _add_cost(spent, grader.usage)
            if feedback is None:
                record.follow_ups = [*record.follow_ups, FollowUp(question=ask or "").model_dump()]
                record.status = FeedbackStatus.ASKED
            else:
                record.feedback = feedback.model_dump(mode="json")
                record.status = FeedbackStatus.READY

    def _fail_feedback(self, response_id: uuid.UUID, error: str) -> None:
        with self.sessions.begin() as session:
            if record := session.get(ResponseRecord, response_id):
                record.status, record.error = FeedbackStatus.FAILED, error

    # --- Mock interviews ----------------------------------------------------------------------

    def _mock_reply(self, interview_id: uuid.UUID) -> None:
        with self.sessions.begin() as session:
            record = session.get(MockInterview, interview_id)
            if record is None or record.status is not MockStatus.THINKING:
                return
            problem, turns = Problem.model_validate(record.problem), _turns(record)
            move_on = record.turns[-1].move_on

        interviewer = self.make_mock()
        try:
            reply = interviewer.reply(problem, turns, move_on=move_on)
        except GenerationError as e:
            raise JobFailed(str(e)) from e

        with self.sessions.begin() as session:
            record = session.get(MockInterview, interview_id)
            if record is None:
                return
            record.turns.append(
                MockTurn(
                    position=len(record.turns),
                    role=Role.INTERVIEWER,
                    stage=reply.stage,
                    text=reply.message,
                )
            )
            record.stage = reply.stage
            record.cost_usd = _add_cost(record.cost_usd, interviewer.usage)
            record.error = None
            if reply.done:
                record.status = MockStatus.SCORING
                jobs.enqueue(session, JobKind.MOCK_SCORE, record.id)
            else:
                record.status = MockStatus.WAITING

    def _mock_score(self, interview_id: uuid.UUID) -> None:
        with self.sessions.begin() as session:
            record = session.get(MockInterview, interview_id)
            if record is None or record.status is not MockStatus.SCORING:
                return
            problem, turns = Problem.model_validate(record.problem), _turns(record)

        scorer = self.make_mock()
        try:
            scorecard = scorer.score(problem, turns)
        except GenerationError as e:
            raise JobFailed(str(e)) from e

        with self.sessions.begin() as session:
            if record := session.get(MockInterview, interview_id):
                record.scorecard = scorecard.model_dump(mode="json")
                record.cost_usd = _add_cost(record.cost_usd, scorer.usage)
                record.error = None
                record.status = MockStatus.DONE

    def _fail_mock(self, interview_id: uuid.UUID, error: str) -> None:
        """Back to the candidate, with the error: they can try the reply or the ending again."""
        with self.sessions.begin() as session:
            if record := session.get(MockInterview, interview_id):
                record.status, record.error = MockStatus.WAITING, error

    # --- A review of submitted code -----------------------------------------------------------

    def _review_code(self, submission_id: uuid.UUID) -> None:
        with self.sessions.begin() as session:
            record = session.get(CodeSubmission, submission_id)
            if record is None:
                return
            record.review_status = HelpStatus.WORKING
            problem = CodingProblem.model_validate(
                session.get_one(CodingProblemRecord, record.problem_id).data
            )
            code, outcome, passed, total = record.code, record.outcome, record.passed, record.total

        reviewer = self.make_reviewer()
        try:
            review = reviewer.review(problem, code, outcome, passed, total)
        except GenerationError as e:
            raise JobFailed(str(e)) from e

        with self.sessions.begin() as session:
            if record := session.get(CodeSubmission, submission_id):
                record.review = review.model_dump(mode="json")
                record.review_cost_usd = reviewer.usage.cost_usd
                record.review_status = HelpStatus.READY

    def _fail_review(self, submission_id: uuid.UUID, error: str) -> None:
        with self.sessions.begin() as session:
            if record := session.get(CodeSubmission, submission_id):
                record.review_status, record.review_error = HelpStatus.FAILED, error

    # --- A question to Alfred -----------------------------------------------------------------

    def _answer_ask(self, ask_id: uuid.UUID) -> None:
        with self.sessions.begin() as session:
            record = session.get(Ask, ask_id)
            if record is None:
                return
            record.status = HelpStatus.WORKING
            question = _ANY_QUESTION.validate_python(record.question.data)
            document = Document.model_validate(record.question.document.content)
            text = record.text
            # What was asked and answered before on this same question, oldest first.
            before = session.scalars(
                select(Ask)
                .where(
                    Ask.question_id == record.question_id,
                    Ask.status == HelpStatus.READY,
                    Ask.created_at <= record.created_at,
                    Ask.id != record.id,
                )
                .order_by(Ask.created_at)
            )
            earlier = [
                Exchange(text=a.text, answer=Answer.model_validate(a.answer).text) for a in before
            ]

        tutor = self.make_tutor()
        try:
            answer = tutor.answer(question, document, text, earlier)
        except GenerationError as e:
            raise JobFailed(str(e)) from e

        with self.sessions.begin() as session:
            if record := session.get(Ask, ask_id):
                record.answer = answer.model_dump(mode="json")
                record.cost_usd = tutor.usage.cost_usd
                record.status = HelpStatus.READY

    def _fail_ask(self, ask_id: uuid.UUID, error: str) -> None:
        with self.sessions.begin() as session:
            if record := session.get(Ask, ask_id):
                record.status, record.error = HelpStatus.FAILED, error


def _asked(session: Session, document_id: uuid.UUID) -> list[str]:
    """The questions that passed the checks on a document, in any set, newest first."""
    data = session.scalars(
        select(QuestionRecord.data)
        .join(PracticeSet)
        .where(
            QuestionRecord.document_id == document_id,
            QuestionRecord.problems.is_(None),
            QuestionRecord.source_id.is_(None),  # a mixed set's copies are already listed
        )
        .order_by(PracticeSet.created_at.desc(), QuestionRecord.position)
        .limit(_ASKED_LIMIT)
    )
    return [question["question"] for question in data]


def _turns(record: MockInterview) -> list[Turn]:
    return [Turn(role=t.role, stage=t.stage, text=t.text) for t in record.turns]


def _add_cost(total: float | None, usage: Usage) -> float | None:
    return None if total is None or usage.cost_usd is None else total + usage.cost_usd


def allocate(count: int, weights: list[int]) -> list[int]:
    """Split `count` questions over documents in proportion to their size.

    Largest-remainder rounding: the parts always add up to `count`.
    """
    total = sum(weights)
    if total == 0:
        return [0] * len(weights)
    exact = [count * weight / total for weight in weights]
    parts = [int(share) for share in exact]
    by_remainder = sorted(range(len(weights)), key=lambda i: exact[i] - parts[i], reverse=True)
    for i in by_remainder[: count - sum(parts)]:
        parts[i] += 1
    return parts


def _cost(*usages: Usage) -> float | None:
    costs = [usage.cost_usd for usage in usages]
    return None if None in costs else sum(c for c in costs if c is not None)
