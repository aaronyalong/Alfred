import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from alfred.db.session import Sessions
from alfred.ingest import Engine
from alfred.mock.interviewer import MockInterviewer
from alfred.worker import Worker
from tests.fake_claude import FakeClaude
from tests.web.test_drills import drills, load

INTERVIEWS = """\
[[problems]]
id = "url-shortener"
title = "A URL shortener"
prompt = "Let's design a URL shortener."
brief = "Secret facts: 100 million new links a month."
"""

SCORECARD = {
    "stages": [
        {
            "stage": "requirements",
            "rating": "solid",
            "went_well": [{"quote": "how many links", "point": "Asked about scale first."}],
            "to_improve": ["Ask about expiry."],
        }
    ],
    "overall": "solid",
    "summary": "A careful start.",
    "focus_next": ["Estimates"],
}


@pytest.fixture
def track(sessions: Sessions, track_dir: Path) -> Path:
    (track_dir / "interviews.toml").write_text(INTERVIEWS)
    load(sessions, track_dir)
    return track_dir


def make_worker(sessions: Sessions, upload_dir: Path, *replies: dict[str, Any]) -> Worker:
    claude = FakeClaude(*(json.dumps(r) for r in replies), model="claude-haiku-5-5")
    return Worker(
        sessions,
        upload_dir,
        engine=Engine.BASELINE,
        make_mock=lambda: MockInterviewer(claude.client),
    )


def start(client: TestClient) -> dict[str, Any]:
    space = drills(client)
    response = client.post(
        f"/api/spaces/{space['id']}/mock-interviews", json={"problem_id": "url-shortener"}
    )
    assert response.status_code == 201
    return response.json()


def say(client: TestClient, interview: dict[str, Any], text: str, **extra: Any) -> Any:
    return client.post(
        f"/api/mock-interviews/{interview['id']}/turns", json={"text": text, **extra}
    )


def get(client: TestClient, interview: dict[str, Any]) -> dict[str, Any]:
    return client.get(f"/api/mock-interviews/{interview['id']}").json()


def test_a_track_lists_its_problems_without_the_brief(client: TestClient, track: Path) -> None:
    space = drills(client)

    assert space["problems"] == [
        {
            "id": "url-shortener",
            "title": "A URL shortener",
            "prompt": "Let's design a URL shortener.",
        }
    ]
    assert "Secret" not in json.dumps(space)


def test_an_interview_opens_with_the_problem_and_waits(client: TestClient, track: Path) -> None:
    interview = start(client)

    assert (interview["status"], interview["stage"], interview["answers"]) == (
        "waiting",
        "requirements",
        0,
    )
    (first,) = interview["turns"]
    assert first["role"] == "interviewer"
    assert first["text"].startswith("Let's design a URL shortener.")
    assert drills(client)["mock_interviews"][0]["title"] == "A URL shortener"


def test_a_whole_interview_from_first_answer_to_scorecard(
    client: TestClient, sessions: Sessions, upload_dir: Path, track: Path
) -> None:
    worker = make_worker(
        sessions,
        upload_dir,
        {"stage": "requirements", "message": "About 100 million a month.", "done": False},
        {"stage": "requirements", "message": "OK. Estimates?", "done": False},
        SCORECARD,
    )
    interview = start(client)

    sent = say(client, interview, "Who uses it, and how many links a month?")
    assert (sent.status_code, sent.json()["status"]) == (202, "thinking")
    assert say(client, interview, "Hello?").status_code == 409  # one reply at a time
    assert worker.run_next()
    after = get(client, interview)
    assert (after["status"], after["turns"][-1]["text"]) == (
        "waiting",
        "About 100 million a month.",
    )

    assert say(client, interview, "Let's move on.", move_on=True).status_code == 202
    assert worker.run_next()
    assert get(client, interview)["stage"] == "estimates"  # the candidate asked to move on

    finished = client.post(f"/api/mock-interviews/{interview['id']}/finish")
    assert (finished.status_code, finished.json()["status"]) == (202, "scoring")
    assert worker.run_next()

    done = get(client, interview)
    assert (done["status"], done["overall"], done["answers"]) == ("done", "solid", 2)
    card = done["scorecard"]
    assert card["stages"][0]["went_well"] == [
        {"text": "Asked about scale first.", "quote": "how many links"}
    ]
    assert [s["rating"] for s in card["stages"][2:]] == ["not_reached"] * 5
    assert done["cost_usd"] > 0
    assert say(client, interview, "One more thing").status_code == 409


def test_the_interviewer_ending_the_interview_queues_the_scorecard(
    client: TestClient, sessions: Sessions, upload_dir: Path, track: Path
) -> None:
    # Five answers per stage at most: the interviewer moves on, and after trade-offs ends it.
    worker = make_worker(
        sessions,
        upload_dir,
        *[{"stage": "tradeoffs", "message": "Thanks!", "done": True}] * 7,
        SCORECARD,
    )
    interview = start(client)
    for _ in range(7):
        say(client, interview, "My answer.", move_on=True)
        assert worker.run_next()
    assert get(client, interview)["status"] == "scoring"

    assert worker.run_next()
    assert get(client, interview)["status"] == "done"


def test_a_failed_reply_can_be_tried_again(
    client: TestClient, sessions: Sessions, upload_dir: Path, track: Path
) -> None:
    worker = make_worker(
        sessions,
        upload_dir,
        {"not": "a reply"},
        {"stage": "requirements", "message": "Go on.", "done": False},
    )
    interview = start(client)
    say(client, interview, "Who uses it?")

    assert worker.run_next()
    failed = get(client, interview)
    assert failed["status"] == "waiting" and failed["error"]
    assert say(client, interview, "Hello?").status_code == 409

    retried = client.post(f"/api/mock-interviews/{interview['id']}/retry")
    assert (retried.status_code, retried.json()["status"]) == (202, "thinking")
    assert worker.run_next()
    assert get(client, interview)["turns"][-1]["text"] == "Go on."


def test_ending_needs_an_answer_and_problems_must_exist(client: TestClient, track: Path) -> None:
    interview = start(client)

    assert client.post(f"/api/mock-interviews/{interview['id']}/finish").status_code == 409
    space = drills(client)
    missing = client.post(f"/api/spaces/{space['id']}/mock-interviews", json={"problem_id": "nope"})
    assert missing.status_code == 404
    assert client.post(f"/api/mock-interviews/{interview['id']}/retry").status_code == 409
