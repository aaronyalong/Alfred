import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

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
def interview_worker(sessions: Sessions, upload_dir: Path) -> Worker:
    claude = FakeClaude(json.dumps(TOPICS), json.dumps(QUESTIONS), json.dumps(FEEDBACK))
    return Worker(
        sessions,
        upload_dir,
        engine=Engine.BASELINE,
        make_generator=lambda: Generator(claude.client),
        make_interviewer=lambda: Interviewer(claude.client),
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
    assert response["feedback"] == {
        "rating": "solid",
        "covered": [True, False],
        "went_well": ["You named the VPC."],
        "to_improve": ["Say what it is a section of."],
        "stronger_answer": FEEDBACK["stronger_answer"],
        "notes": [],
    }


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
