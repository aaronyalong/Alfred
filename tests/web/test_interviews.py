import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from alfred.db.models import FeedbackStatus, ResponseRecord
from alfred.db.session import Sessions
from alfred.ingest import Engine
from alfred.questions.generate import Generator
from alfred.questions.interview import Interviewer
from alfred.worker import Worker
from tests.fake_claude import FakeClaude
from tests.questions.test_generate import SLIDE_2, TOPICS
from tests.web.test_api import PDF, ready_document

QUESTIONS = {
    "questions": [
        {
            "document": 1,
            "page": 2,
            "quote": "a logically isolated section of the AWS cloud",
            "kind": "walkthrough",
            "question": "Walk me through how you isolated the network.",
            "key_points": ["A VPC is logically isolated", "It is a section of the AWS cloud"],
        },
        {
            "document": 1,
            "page": 2,
            "quote": "something the slide never says",
            "kind": "decision",
            "question": "Why not a second region?",
            "key_points": ["A", "B"],
        },
    ]
}
FEEDBACK = {
    "covered": [True, False],
    "rating": "solid",
    "went_well": ["You named the VPC."],
    "to_improve": ["Say what it is a section of."],
    "stronger_answer": "I put it in a VPC: a logically isolated section of the AWS cloud.",
}


@pytest.fixture
def interview_claude() -> FakeClaude:
    # A first answer is rated solid; any later one strong (the last reply repeats).
    return FakeClaude(
        json.dumps(TOPICS),
        json.dumps(QUESTIONS),
        json.dumps(FEEDBACK),
        json.dumps({**FEEDBACK, "rating": "strong", "covered": [True, True]}),
    )


@pytest.fixture
def interview_worker(sessions: Sessions, upload_dir: Path, interview_claude: FakeClaude) -> Worker:
    return Worker(
        sessions,
        upload_dir,
        engine=Engine.BASELINE,
        make_generator=lambda: Generator(interview_claude.client),
        make_interviewer=lambda: Interviewer(interview_claude.client),
        make_grader=lambda: Interviewer(interview_claude.client, model="claude-haiku-5-5"),
    )


def about_you(client: TestClient, worker: Worker, lecture: Path) -> tuple[str, str]:
    """An About you space with one read document: (space id, document id)."""
    space_id = client.post("/api/spaces", json={"name": "About you", "kind": "personal"}).json()[
        "id"
    ]
    with lecture.open("rb") as f:
        upload = client.post(
            f"/api/spaces/{space_id}/documents", files={"file": ("me.pdf", f, PDF)}
        )
    assert worker.run_next()
    return space_id, upload.json()["id"]


def start_round(client: TestClient, space_id: str, document_id: str, **body: Any) -> Any:
    return client.post(
        f"/api/spaces/{space_id}/sets",
        json={"document_ids": [document_id], "count": 2, "format": "interview", **body},
    )


def test_an_interview_round_asks_open_questions_with_key_points(
    client: TestClient, interview_worker: Worker, lecture: Path
) -> None:
    space_id, document_id = about_you(client, interview_worker, lecture)

    started = start_round(client, space_id, document_id)
    assert started.status_code == 202
    assert started.json()["name"] == "Interview round 1"
    assert interview_worker.run_next()

    detail = client.get(f"/api/sets/{started.json()['id']}").json()
    assert (detail["status"], detail["questions"], detail["space_kind"]) == (
        "ready",
        1,  # the one quoting a sentence the page doesn't have was rejected
        "personal",
    )
    (item,) = detail["items"]
    assert item["type"] == "interview"
    assert (item["kind"], item["question"]) == (
        "walkthrough",
        "Walk me through how you isolated the network.",
    )
    assert item["key_points"] == ["A VPC is logically isolated", "It is a section of the AWS cloud"]
    assert item["source"]["page"] == 2 and item["source"]["quote"] in SLIDE_2

    # Rounds are answered one question at a time, not graded as a quiz.
    attempt = client.post(f"/api/sets/{detail['id']}/attempts", json={"answers": []})
    assert attempt.status_code == 409
    assert start_round(client, space_id, document_id).json()["name"] == "Interview round 2"


def test_an_answer_gets_feedback_from_the_worker(
    client: TestClient, interview_worker: Worker, lecture: Path
) -> None:
    space_id, document_id = about_you(client, interview_worker, lecture)
    set_id = start_round(client, space_id, document_id).json()["id"]
    assert interview_worker.run_next()
    (item,) = client.get(f"/api/sets/{set_id}").json()["items"]

    sent = client.post(f"/api/questions/{item['id']}/responses", json={"text": "I used a VPC."})
    assert sent.status_code == 202
    assert (sent.json()["status"], sent.json()["feedback"]) == ("queued", None)

    assert interview_worker.run_next()

    response = client.get(f"/api/responses/{sent.json()['id']}").json()
    assert (response["status"], response["text"]) == ("ready", "I used a VPC.")
    assert (response["follow_ups"], response["depth"]) == ([], 0)
    assert response["feedback"] == {
        "rating": "solid",
        "covered": [True, False],
        "went_well": ["You named the VPC."],
        "to_improve": ["Say what it is a section of."],
        "stronger_answer": FEEDBACK["stronger_answer"],
        "notes": [],
    }


def test_questions_are_written_by_the_main_model_and_answers_read_by_the_cheaper_one(
    client: TestClient, interview_worker: Worker, interview_claude: FakeClaude, lecture: Path
) -> None:
    space_id, document_id = about_you(client, interview_worker, lecture)
    set_id = start_round(client, space_id, document_id).json()["id"]
    assert interview_worker.run_next()
    (item,) = client.get(f"/api/sets/{set_id}").json()["items"]
    client.post(f"/api/questions/{item['id']}/responses", json={"text": "I used a VPC."})
    assert interview_worker.run_next()

    written, read = interview_claude.requests[-2:]
    assert (written["model"], read["model"]) == ("claude-opus-5-5", "claude-haiku-5-5")


def test_a_retaken_round_shows_how_each_question_went_last_time(
    client: TestClient, interview_worker: Worker, lecture: Path
) -> None:
    space_id, document_id = about_you(client, interview_worker, lecture)
    set_id = start_round(client, space_id, document_id).json()["id"]
    assert interview_worker.run_next()

    def round_now() -> tuple[int, str | None]:
        (listed,) = client.get(f"/api/spaces/{space_id}").json()["sets"]
        detail = client.get(f"/api/sets/{set_id}").json()
        assert detail["answered"] == listed["answered"]
        return listed["answered"], detail["items"][0]["last_rating"]

    assert round_now() == (0, None)
    (item,) = client.get(f"/api/sets/{set_id}").json()["items"]
    question = f"/api/questions/{item['id']}/responses"

    # An answer still waiting for feedback doesn't count yet.
    client.post(question, json={"text": "I used a VPC."})
    assert round_now() == (0, None)
    assert interview_worker.run_next()
    assert round_now() == (1, "solid")

    # Answering the same question again is a retake: still one question answered, and the
    # newer rating replaces the older one.
    client.post(question, json={"text": "A VPC: a logically isolated section of AWS."})
    assert interview_worker.run_next()
    assert round_now() == (1, "strong")


def test_rounds_belong_to_about_you_and_quizzes_to_courses(
    client: TestClient, interview_worker: Worker, worker: Worker, lecture: Path
) -> None:
    space_id, document_id = about_you(client, interview_worker, lecture)
    assert start_round(client, space_id, document_id, format="mixed").status_code == 422

    course_id, course_document = ready_document(client, worker, lecture)
    assert start_round(client, course_id, course_document).status_code == 422


def test_only_interview_questions_take_typed_answers(
    client: TestClient, worker: Worker, lecture: Path
) -> None:
    course_id, document_id = ready_document(client, worker, lecture)
    created = client.post(f"/api/spaces/{course_id}/sets", json={"document_ids": [document_id]})
    assert worker.run_next()
    item = client.get(f"/api/sets/{created.json()['id']}").json()["items"][0]

    answered = client.post(f"/api/questions/{item['id']}/responses", json={"text": "B"})
    assert answered.status_code == 409
    empty = client.post(f"/api/questions/{item['id']}/responses", json={"text": ""})
    assert empty.status_code == 422


# --- Follow-ups ---------------------------------------------------------------------------------


def ask(text: str) -> str:
    return json.dumps({"done": False, "follow_up": text})


NOTHING_TO_ASK = json.dumps({"done": True, "follow_up": ""})


def following_up(
    client: TestClient, sessions: Sessions, upload_dir: Path, lecture: Path, *replies: str
) -> tuple[Worker, FakeClaude, str]:
    """A round under way, where the model then gives `replies` in order: (the worker, the
    fake model, the question's responses address)."""
    fake = FakeClaude(json.dumps(TOPICS), json.dumps(QUESTIONS), *replies)
    worker = Worker(
        sessions,
        upload_dir,
        engine=Engine.BASELINE,
        make_generator=lambda: Generator(fake.client),
        make_interviewer=lambda: Interviewer(fake.client),
        make_grader=lambda: Interviewer(fake.client, model="claude-haiku-5-5"),
    )
    space_id, document_id = about_you(client, worker, lecture)
    set_id = start_round(client, space_id, document_id).json()["id"]
    assert worker.run_next()
    (item,) = client.get(f"/api/sets/{set_id}").json()["items"]
    return worker, fake, f"/api/questions/{item['id']}/responses"


def test_the_interviewer_asks_follow_ups_then_gives_feedback_on_the_whole_exchange(
    client: TestClient, sessions: Sessions, upload_dir: Path, lecture: Path
) -> None:
    worker, fake, question = following_up(
        client,
        sessions,
        upload_dir,
        lecture,
        ask("Why a VPC?"),
        ask("What did it cost?"),
        json.dumps(FEEDBACK),
    )

    sent = client.post(question, json={"text": "I used a VPC.", "follow_ups": 2}).json()
    response = f"/api/responses/{sent['id']}"
    assert (sent["status"], sent["depth"], sent["follow_ups"]) == ("queued", 2, [])
    assert worker.run_next()

    asked = client.get(response).json()
    assert (asked["status"], asked["feedback"]) == ("asked", None)
    assert asked["follow_ups"] == [{"question": "Why a VPC?", "answer": None}]

    replied = client.post(f"{response}/replies", json={"text": "To isolate it."})
    assert (replied.status_code, replied.json()["status"]) == (202, "queued")
    assert client.post(f"{response}/replies", json={"text": "Twice"}).status_code == 409
    assert worker.run_next()
    second = client.get(response).json()
    assert [f["question"] for f in second["follow_ups"]] == ["Why a VPC?", "What did it cost?"]

    client.post(f"{response}/replies", json={"text": "Nothing extra."})
    assert worker.run_next()
    done = client.get(response).json()
    assert (done["status"], done["feedback"]["rating"]) == ("ready", "solid")
    assert done["follow_ups"] == [
        {"question": "Why a VPC?", "answer": "To isolate it."},
        {"question": "What did it cost?", "answer": "Nothing extra."},
    ]
    # Two follow-ups were allowed, so the third call went straight to the feedback, and it
    # read everything that was said.
    assert len(fake.requests) == 5
    said = fake.requests[-1]["messages"][0]["content"][1]["text"]
    assert "To isolate it." in said and "Nothing extra." in said
    assert {r["model"] for r in fake.requests[2:]} == {"claude-haiku-5-5"}

    with sessions() as session:
        record = session.get(ResponseRecord, uuid.UUID(sent["id"]))
        assert record and record.cost_usd  # one total over the three calls


def test_with_nothing_worth_asking_the_feedback_comes_at_once(
    client: TestClient, sessions: Sessions, upload_dir: Path, lecture: Path
) -> None:
    worker, fake, question = following_up(
        client, sessions, upload_dir, lecture, NOTHING_TO_ASK, json.dumps(FEEDBACK)
    )
    sent = client.post(question, json={"text": "I don't remember.", "follow_ups": 2}).json()
    assert worker.run_next()
    response = client.get(f"/api/responses/{sent['id']}").json()
    assert (response["status"], response["follow_ups"]) == ("ready", [])
    assert len(fake.requests) == 4  # one job: the follow-up call, then the feedback


def test_a_follow_up_can_be_skipped_for_feedback_on_what_was_said(
    client: TestClient, sessions: Sessions, upload_dir: Path, lecture: Path
) -> None:
    worker, fake, question = following_up(
        client, sessions, upload_dir, lecture, ask("Why a VPC?"), json.dumps(FEEDBACK)
    )
    sent = client.post(question, json={"text": "I used a VPC.", "follow_ups": 2}).json()
    response = f"/api/responses/{sent['id']}"
    assert client.post(f"{response}/finish").status_code == 409  # nothing asked yet
    assert worker.run_next()

    skipped = client.post(f"{response}/finish")
    assert (skipped.status_code, skipped.json()["follow_ups"]) == (202, [])
    assert worker.run_next()
    done = client.get(response).json()
    assert (done["status"], done["follow_ups"], done["depth"]) == ("ready", [], 0)
    assert "<follow_up" not in fake.requests[-1]["messages"][0]["content"][1]["text"]


def test_a_failed_follow_up_can_be_tried_again_without_losing_the_answers(
    client: TestClient, sessions: Sessions, upload_dir: Path, lecture: Path
) -> None:
    worker, _, question = following_up(
        client, sessions, upload_dir, lecture, ask("Why a VPC?"), "not json", json.dumps(FEEDBACK)
    )
    sent = client.post(question, json={"text": "I used a VPC.", "follow_ups": 1}).json()
    response = f"/api/responses/{sent['id']}"
    assert client.post(f"{response}/retry").status_code == 409  # nothing failed
    assert worker.run_next()
    client.post(f"{response}/replies", json={"text": "To isolate it."})
    assert worker.run_next()  # the feedback comes back unreadable

    failed = client.get(response).json()
    assert failed["status"] == "failed" and failed["error"]
    assert failed["follow_ups"] == [{"question": "Why a VPC?", "answer": "To isolate it."}]

    assert client.post(f"{response}/retry").json()["status"] == "queued"
    assert worker.run_next()
    done = client.get(response).json()
    assert (done["status"], done["error"], done["feedback"]["rating"]) == ("ready", None, "solid")


def test_follow_ups_are_limited_and_an_open_one_is_not_an_answered_question(
    client: TestClient, sessions: Sessions, upload_dir: Path, lecture: Path
) -> None:
    worker, _, question = following_up(client, sessions, upload_dir, lecture, ask("Why a VPC?"))
    assert client.post(question, json={"text": "x", "follow_ups": 3}).status_code == 422

    sent = client.post(question, json={"text": "I used a VPC.", "follow_ups": 2}).json()
    assert worker.run_next()
    with sessions() as session:
        record = session.get(ResponseRecord, uuid.UUID(sent["id"]))
        assert record and record.status is FeedbackStatus.ASKED
    # No feedback yet, so the round counts nothing as answered.
    (space,) = client.get("/api/spaces", params={"kind": "personal"}).json()
    (listed,) = client.get(f"/api/spaces/{space['id']}").json()["sets"]
    assert listed["answered"] == 0
