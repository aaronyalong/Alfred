"""Built-in interview prep: per topic, notes and a question bank written ahead of time.

A track (AI engineering, system design, ...) is a folder in `tracks/`: `track.toml` names it
and orders its topics, and each topic is two files:
- `<topic>.md`: the notes. One section per "## " heading. They become a Document like an
  upload, so every bank question cites a section with an exact quote and passes the same
  checks as generated questions, and Claude can write new questions from them on request.
- `<topic>.toml`: the question bank. Each question names the section it is about; that
  section is also its topic, for tracking mistakes.

A track may also have `interviews.toml`: problems for mock design interviews (alfred.mock),
and a `coding/` folder of coding problems (alfred.coding).

Loading a track that breaks a rule raises BankError with every problem, so a bad question is
caught by the tests, not shown to a student.
"""

import hashlib
import re
import tomllib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from alfred.coding import CodingError, CodingProblem, read_coding
from alfred.db.models import (
    Base,
    CodingProblemRecord,
    DocumentRecord,
    DocumentStatus,
    PracticeSet,
    QuestionRecord,
    SetFormat,
    SetOrigin,
    SetStatus,
    Space,
    SpaceKind,
)
from alfred.ingest import Block, BlockKind, Document, Page, SourceFormat, Unit
from alfred.mock import Problem, ProblemError, read_problems
from alfred.questions import Bloom, MultipleChoice, Question, Source, TopicMap, TrueFalse
from alfred.questions.checks import check_set
from alfred.questions.models import Topic as TopicEntry

TRACKS = Path(__file__).parent / "tracks"
PARSER = "alfred-notes 1"
# Ids are derived from names, so loading again updates the same rows and keeps the scores.
_NAMESPACE = uuid.UUID("5f0c6a52-2d4e-4f0e-9b4a-6c1f3e1d7a90")
# The app lists tracks and topics by creation time, so that time is set from their order in
# the files: a topic added later still appears where track.toml puts it.
_ORDER_BASE = datetime(2026, 1, 1, tzinfo=UTC)


class BankError(Exception):
    """A track's files break a rule. The message lists every problem found."""


@dataclass(frozen=True)
class Topic:
    slug: str
    document: Document
    topics: TopicMap  # one per section of the notes
    questions: tuple[tuple[str, Question], ...]  # (id in the bank, question)

    @property
    def title(self) -> str:
        return self.document.source_name


@dataclass(frozen=True)
class Track:
    slug: str
    name: str
    topics: tuple[Topic, ...]
    problems: tuple[Problem, ...] = ()  # for mock interviews
    coding: tuple[CodingProblem, ...] = ()


def load_tracks(root: Path = TRACKS) -> list[Track]:
    return [load_track(folder) for folder in sorted(root.iterdir()) if folder.is_dir()]


def load_track(folder: Path) -> Track:
    meta = tomllib.loads((folder / "track.toml").read_text(encoding="utf-8"))
    topics: list[Topic] = []
    problems: list[str] = []
    for slug in meta["topics"]:
        try:
            topics.append(load_topic(folder, slug))
        except BankError as e:
            problems.append(str(e))
    interviews: tuple[Problem, ...] = ()
    try:
        interviews = read_problems(folder / "interviews.toml")
    except ProblemError as e:
        problems.append(str(e))
    coding: tuple[CodingProblem, ...] = ()
    try:
        coding = read_coding(folder, list(meta.get("coding", [])))
    except CodingError as e:
        problems.append(str(e))
    if problems:
        raise BankError("\n".join(problems))
    return Track(
        slug=folder.name,
        name=meta["name"],
        topics=tuple(topics),
        problems=interviews,
        coding=coding,
    )


def load_topic(folder: Path, slug: str) -> Topic:
    document = read_notes(folder / f"{slug}.md")
    topics = section_topics(document)
    questions = read_bank(folder / f"{slug}.toml", document, topics)
    return Topic(slug=slug, document=document, topics=topics, questions=questions)


def read_notes(path: Path) -> Document:
    """Markdown notes as a Document: a "# " title, then one section per "## " heading."""
    raw = path.read_bytes()
    lines = raw.decode("utf-8").splitlines()
    if not lines or not lines[0].startswith("# "):
        raise BankError(f"{path.name}: the first line must be the title, as '# Title'")
    title = lines[0][2:].strip()

    sections: list[tuple[str, list[str]]] = []
    for line in lines[1:]:
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif sections:
            sections[-1][1].append(line)
        elif line.strip():
            raise BankError(f"{path.name}: text before the first '## ' section")
    if not sections:
        raise BankError(f"{path.name}: no '## ' sections")

    pages = [
        Page(
            number=n,
            blocks=(
                Block(kind=BlockKind.TITLE, text=heading),
                *(Block(kind=BlockKind.TEXT, text=p) for p in _paragraphs(body)),
            ),
        )
        for n, (heading, body) in enumerate(sections, 1)
    ]
    return Document(
        source_name=title,
        source_sha256=hashlib.sha256(raw).hexdigest(),
        format=SourceFormat.MARKDOWN,
        unit=Unit.SECTION,
        parser=PARSER,
        pages=tuple(pages),
    )


def _paragraphs(lines: list[str]) -> list[str]:
    paragraphs: list[list[str]] = [[]]
    for line in lines:
        if line.strip():
            paragraphs[-1].append(line.rstrip())
        elif paragraphs[-1]:
            paragraphs.append([])
    return ["\n".join(p) for p in paragraphs if p]


def section_topics(document: Document) -> TopicMap:
    """Each section of the notes is a topic, named by its heading."""
    entries = [
        TopicEntry(id=_slug(page.blocks[0].text), name=page.blocks[0].text, pages=(page.number,))
        for page in document.pages
    ]
    if len({e.id for e in entries}) != len(entries):
        raise BankError(f"{document.source_name}: two sections have the same heading")
    return TopicMap(document_sha256=document.source_sha256, topics=tuple(entries))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def read_bank(path: Path, document: Document, topics: TopicMap) -> tuple[tuple[str, Question], ...]:
    """The bank's questions, each checked against the notes like a generated one."""
    entries: list[dict[str, Any]] = tomllib.loads(path.read_text(encoding="utf-8"))["questions"]
    ids = [str(entry.get("id", "")) for entry in entries]
    problems = [f"{path.name}: question {n} has no id" for n, i in enumerate(ids, 1) if not i]
    problems += [f"{path.name}: id {i} is used twice" for i in sorted(set(ids)) if ids.count(i) > 1]

    questions: list[Question] = []
    for qid, entry in zip(ids, entries, strict=True):
        try:
            questions.append(_question(entry, topics))
        except (KeyError, IndexError, TypeError, ValueError) as e:
            problems.append(f"{path.name} {qid}: {e!r}")
    if problems:
        raise BankError("\n".join(problems))

    passed, rejected, warnings = check_set(questions, document, {t.id for t in topics.topics})
    problems += [f"{path.name}: {warning}" for warning in warnings]
    for item in rejected:
        qid = ids[questions.index(item.question)]
        problems.append(f"{path.name} {qid}: {'; '.join(item.problems)}")
    if problems:
        raise BankError("\n".join(problems))
    return tuple(zip(ids, passed, strict=True))


def _question(entry: dict[str, Any], topics: TopicMap) -> Question:
    section: int = entry["section"]
    common: dict[str, Any] = {
        "question": entry["question"],
        "explanation": entry["explanation"],
        "bloom": Bloom(entry["bloom"]),
        "topic_ids": (topics.topics[section - 1].id,),
        "source": Source(page=section, quote=entry["quote"]),
    }
    if "options" in entry:
        return MultipleChoice(**common, options=tuple(entry["options"]), answer=entry["answer"])
    if not isinstance(entry["answer"], bool):
        raise ValueError("a question without options is true/false: its answer must be a bool")
    return TrueFalse(**common, answer=entry["answer"])


# --- Into the database ---------------------------------------------------------------------


@dataclass(frozen=True)
class Synced:
    tracks: int
    topics: int
    questions: int
    coding: int = 0


def sync(session: Session, tracks: list[Track]) -> Synced:
    """Make the database hold exactly these tracks: create, update or remove their spaces,
    notes, bank sets and questions. Rows keep their ids, so attempts and scores stay.

    Sets Claude wrote from the notes stay too, unless their topic was removed.
    """
    wanted: set[uuid.UUID] = set()
    topics = questions = coding = 0
    for position, track in enumerate(tracks):
        space = _get_or_add(session, Space, _id(track.slug), kind=SpaceKind.DRILLS)
        space.name = track.name
        space.problems = [problem.model_dump() for problem in track.problems] or None
        space.created_at = _ORDER_BASE + timedelta(days=position)
        wanted.add(space.id)
        kept_documents: set[uuid.UUID] = set()
        for order, topic in enumerate(track.topics):
            document = _sync_notes(session, space, track, topic)
            document.created_at = _ORDER_BASE + timedelta(minutes=order)
            kept_documents.add(document.id)
            _sync_bank(session, space, track, topic, document).created_at = document.created_at
            topics += 1
            questions += len(topic.questions)
        for document in list(space.documents):
            if document.id not in kept_documents:
                session.delete(document)
        for practice_set in list(space.sets):
            # A bank set is gone with its topic; so is any set left without notes.
            if practice_set.origin is SetOrigin.BANK and practice_set.id not in {
                _id(track.slug, t.slug, "bank") for t in track.topics
            }:
                session.delete(practice_set)
        _sync_coding(space, track)
        coding += len(track.coding)
    for space in session.scalars(select(Space).where(Space.kind == SpaceKind.DRILLS)):
        if space.id not in wanted:
            session.delete(space)
    session.flush()
    return Synced(tracks=len(tracks), topics=topics, questions=questions, coding=coding)


def _id(*parts: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, "/".join(parts))


def _get_or_add[T: Base](
    session: Session, model: type[T], record_id: uuid.UUID, **fields: Any
) -> T:
    record = session.get(model, record_id)
    if record is None:
        record = model(id=record_id, **fields)
        session.add(record)
    return record


def _sync_notes(session: Session, space: Space, track: Track, topic: Topic) -> DocumentRecord:
    document = topic.document
    record = _get_or_add(session, DocumentRecord, _id(track.slug, topic.slug), space=space)
    record.name = topic.title
    record.status = DocumentStatus.READY
    record.error = None
    record.content = document.model_dump(mode="json")
    record.topics = topic.topics.model_dump(mode="json")
    record.format = document.format.value
    record.unit = document.unit.value
    record.pages = len(document.pages)
    record.flagged_pages = 0
    record.topic_count = len(topic.topics.topics)
    record.cost_usd = 0.0
    return record


def _sync_bank(
    session: Session, space: Space, track: Track, topic: Topic, document: DocumentRecord
) -> PracticeSet:
    record = _get_or_add(
        session,
        PracticeSet,
        _id(track.slug, topic.slug, "bank"),
        space=space,
        origin=SetOrigin.BANK,
        count=0,
        format=SetFormat.MIXED,
    )
    record.name = topic.title
    record.status = SetStatus.READY
    record.error = None
    record.count = len(topic.questions)
    record.format = _format(topic)
    record.cost_usd = 0.0
    record.documents = [document]

    current = {q.id: q for q in record.questions}
    rows: list[QuestionRecord] = []
    for position, (qid, question) in enumerate(topic.questions):
        row_id = _id(track.slug, topic.slug, "bank", qid)
        row = current.pop(row_id, None) or QuestionRecord(id=row_id)
        row.document_id = document.id
        row.position = position
        row.data = question.model_dump(mode="json")
        row.problems = None
        rows.append(row)
    record.questions = rows  # questions removed from the bank are deleted, with their answers
    return record


def _format(topic: Topic) -> SetFormat:
    kinds = {question.type for _, question in topic.questions}
    if kinds == {"multiple_choice"}:
        return SetFormat.MULTIPLE_CHOICE
    if kinds == {"true_false"}:
        return SetFormat.TRUE_FALSE
    return SetFormat.MIXED


def _sync_coding(space: Space, track: Track) -> None:
    """The track's coding problems, by id: a problem removed from the files goes, with its
    submissions."""
    current = {p.id: p for p in space.coding_problems}
    rows: list[CodingProblemRecord] = []
    for position, problem in enumerate(track.coding):
        row_id = _id(track.slug, "coding", problem.id)
        row = current.pop(row_id, None) or CodingProblemRecord(id=row_id)
        row.position = position
        row.data = problem.model_dump(mode="json")
        rows.append(row)
    space.coding_problems = rows
