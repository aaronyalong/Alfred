import json
from typing import Any

import pytest

from alfred.ingest import Block, BlockKind, Document, Page, SourceFormat, Unit
from alfred.questions import FollowUp, InterviewKind, InterviewQuestion, Rating, Source
from alfred.questions.generate import GenerationError
from alfred.questions.interview import Interviewer, untraced_numbers
from tests.fake_claude import FakeClaude

# A made-up candidate's material: a project page and a resume.
DECISION = "We kept vector search for answers, since hybrid only helped the first result."
RESULT = "Hybrid search reached 0.90 top-3, against 0.80 for vector search alone."
ROLE = "Led the back end of a 5-person team: ingestion, tenancy and the alert loop."


def page(number: int, *texts: str) -> Page:
    return Page(number=number, blocks=tuple(Block(kind=BlockKind.TEXT, text=t) for t in texts))


def document(name: str, *pages: Page) -> Document:
    return Document(
        source_name=name,
        source_sha256=name[0] * 64,
        format=SourceFormat.HTML,
        unit=Unit.SECTION,
        parser="test",
        pages=pages,
    )


PROJECT = document("Ledger", page(1, "Ledger"), page(2, DECISION, RESULT))
RESUME = document("Resume.pdf", page(1, ROLE))


def drafted(**fields: Any) -> dict[str, Any]:
    return {
        "document": 1,
        "page": 2,
        "quote": "hybrid only helped the first result",
        "kind": "decision",
        "question": "Why did answers keep vector search when search moved to hybrid?",
        "key_points": ["Hybrid only helped the first result", "0.90 against 0.80 top-3"],
        **fields,
    }


def interviewer(*replies: dict[str, Any]) -> tuple[Interviewer, FakeClaude]:
    fake = FakeClaude(*(json.dumps(r) for r in replies))
    return Interviewer(fake.client), fake


def test_questions_are_written_over_all_documents_and_checked() -> None:
    questions = [
        drafted(),
        drafted(
            document=2,
            page=1,
            quote="Led the back end of a 5-person team",
            kind="role",
            question="What was yours on that team?",
        ),
        drafted(quote="a sentence the page never says", question="About something unsaid?"),
        drafted(document=3, question="About a document that isn't there?"),
        drafted(key_points=["Only one point"], question="Too few points?"),
        drafted(),  # the first one again
    ]
    writer, fake = interviewer({"questions": questions})

    result = writer.write([PROJECT, RESUME], count=6)

    assert [(d.document, d.problems) for d in result] == [
        (0, ()),
        (1, ()),
        (0, ("quote not found on section 2",)),
        (0, ("cites document 3, which doesn't exist",)),
        (0, ("needs 2 to 3 key points, has 1",)),
        (0, ("duplicates an earlier question",)),
    ]
    assert result[1].question == InterviewQuestion(
        kind=InterviewKind.ROLE,
        question="What was yours on that team?",
        key_points=("Hybrid only helped the first result", "0.90 against 0.80 top-3"),
        source=Source(page=1, quote="Led the back end of a 5-person team"),
    )
    # One request: both documents, numbered, marked for caching, then the ask.
    (request,) = fake.requests
    material, ask = request["messages"][0]["content"]
    assert '<document number="1" name="Ledger"' in material["text"]
    assert '<document number="2" name="Resume.pdf"' in material["text"]
    assert material["cache_control"] == {"type": "ephemeral"}
    assert ask["text"] == "Write 6 interview questions."


QUESTION = InterviewQuestion(
    kind=InterviewKind.DECISION,
    question="Why keep vector search for answers?",
    key_points=("Hybrid only helped the first result", "0.90 against 0.80 top-3", "Ask uses 5"),
    source=Source(page=2, quote="hybrid only helped the first result"),
)


def feedback(**fields: Any) -> dict[str, Any]:
    return {
        "covered": [True, False, False],
        "rating": "solid",
        "went_well": ["You named the reason.", "Short.", "Clear.", "A fourth is one too many."],
        "to_improve": ["Give the numbers."],
        "stronger_answer": "I kept vector search: hybrid reached 0.90 against 0.80, but only "
        "for the first result.",
        **fields,
    }


def test_feedback_follows_the_key_points_and_keeps_a_grounded_stronger_answer() -> None:
    coach, fake = interviewer(feedback())

    result = coach.feedback(QUESTION, "Hybrid only helped the top result.", PROJECT)

    assert result.rating is Rating.SOLID
    assert result.covered == (True, False, False)
    assert len(result.went_well) == 3  # at most three
    assert result.stronger_answer is not None and "0.90" in result.stronger_answer
    assert result.notes == ()
    content = fake.requests[0]["messages"][0]["content"]
    assert "<answer>\nHybrid only helped the top result.\n</answer>" in content[1]["text"]
    assert "3. Ask uses 5" in content[1]["text"]


def test_a_stronger_answer_with_a_made_up_number_is_left_out() -> None:
    invented = "I kept vector search, which cut latency by 40% and saved $1,200 a month."
    coach, _ = interviewer(feedback(stronger_answer=invented, covered=[True]))

    result = coach.feedback(QUESTION, "It was faster, about 30% I think.", PROJECT)

    assert result.stronger_answer is None
    assert result.notes == (
        'I left out a stronger version of your answer: it used "40" and "1,200", '
        "which I couldn't find in your answer or your material.",
    )
    assert result.covered == (True, False, False)  # padded to one per key point


ASKED = FollowUp(question="How much better was hybrid?", answer="About 0.9 against 0.8.")


def test_a_follow_up_digs_into_what_was_said_so_far() -> None:
    coach, fake = interviewer({"done": False, "follow_up": " What did hybrid cost you? "})

    asked = coach.follow_up(QUESTION, "Hybrid only helped the top result.", PROJECT, [ASKED])

    assert asked == "What did hybrid cost you?"
    request = fake.requests[0]
    assert "one level deeper" in request["system"]
    document, said = request["messages"][0]["content"]
    assert DECISION in document["text"] and document["cache_control"] == {"type": "ephemeral"}
    assert "<answer>\nHybrid only helped the top result.\n</answer>" in said["text"]
    assert (
        '<follow_up number="1">\n<interviewer>How much better was hybrid?</interviewer>\n'
        "<answer>\nAbout 0.9 against 0.8.\n</answer>\n</follow_up>"
    ) in said["text"]


def test_no_follow_up_when_there_is_nothing_left_to_ask_or_it_repeats_a_question() -> None:
    def ask(reply: dict[str, Any]) -> str | None:
        coach, _ = interviewer(reply)
        return coach.follow_up(QUESTION, "I don't remember.", PROJECT, [ASKED])

    assert ask({"done": True, "follow_up": ""}) is None
    assert ask({"done": True, "follow_up": "One more?"}) is None  # done wins
    assert ask({"done": False, "follow_up": "  "}) is None
    # The same question again, whatever its case and spacing, is not a follow-up.
    assert ask({"done": False, "follow_up": "how much  better was HYBRID?"}) is None
    assert ask({"done": False, "follow_up": QUESTION.question.upper()}) is None


def test_a_follow_up_is_one_question_and_gives_away_no_number() -> None:
    def ask(follow_up: str) -> str | None:
        coach, _ = interviewer({"done": False, "follow_up": follow_up})
        return coach.follow_up(QUESTION, "Hybrid got 0.9, so I kept it.", PROJECT, [ASKED])

    # Only the first question is asked.
    two = "You said 0.9. Measured on what? And what would change your mind?"
    assert ask(two) == "You said 0.9. Measured on what?"
    # 0.9 is the candidate's own number, 0.8 came from their reply to the first follow-up.
    assert ask("Why is 0.9 against 0.8 enough?") == "Why is 0.9 against 0.8 enough?"
    # A number nobody has said comes from the answer sheet: no follow-up, feedback instead.
    assert ask("And the 50 labelled questions, who wrote them?") is None


def test_feedback_reads_the_follow_ups_and_traces_numbers_to_any_answer() -> None:
    stronger = "I kept vector search: hybrid scored 0.9 against 0.8, and it took 3 weeks."
    coach, fake = interviewer(feedback(stronger_answer=stronger))
    took = FollowUp(question="How long did it take?", answer="3 weeks.")

    result = coach.feedback(QUESTION, "Hybrid only helped the top result.", PROJECT, [ASKED, took])

    # "3" is in a follow-up answer, "0.9" in another: neither is made up.
    assert result.stronger_answer == stronger
    said = fake.requests[0]["messages"][0]["content"][1]["text"]
    assert said.count("<follow_up") == 2 and "3 weeks." in said
    assert "judge the whole exchange" in " ".join(fake.requests[0]["system"].split())


def test_numbers_are_traced_to_the_answer_or_the_material() -> None:
    assert untraced_numbers("0.90 against 0.80, 1,200 rows", "scored 0.90", "0.80 and 1200") == []
    assert untraced_numbers("40% then 40% and 7", "nothing here") == ["40", "7"]


def test_a_refusal_raises_generation_error() -> None:
    fake = FakeClaude("{}", stop_reason="refusal")

    with pytest.raises(GenerationError, match="declined"):
        Interviewer(fake.client).feedback(QUESTION, "An answer.", PROJECT)
