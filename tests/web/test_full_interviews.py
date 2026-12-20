import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from alfred.db.models import QuestionRecord
from alfred.db.session import Sessions
from alfred.worker import Worker
from tests.test_coding import GOOD, write
from tests.web.test_coding import problem, submit
from tests.web.test_drills import load
from tests.web.test_interviews import about_you, start_round
from tests.web.test_mock_interviews import INTERVIEWS, SCORECARD, make_worker

pytest_plugins = ["tests.web.test_interviews"]  # its fake interviewer, for the round


@pytest.fixture
def track(sessions: Sessions, track_dir: Path) -> Path:
    """A track with one coding problem and one design problem."""
    write(track_dir, "double", GOOD)
    with (track_dir / "track.toml").open("a") as f:
        f.write('coding = ["double"]\n')
    (track_dir / "interviews.toml").write_text(INTERVIEWS)
    load(sessions, track_dir)
    return track_dir


def start(client: TestClient) -> dict[str, Any]:
    response = client.post("/api/full-interviews")
    assert response.status_code == 201
    return response.json()


def get(client: TestClient, interview: dict[str, Any]) -> dict[str, Any]:
    return client.get(f"/api/full-interviews/{interview['id']}").json()


def move_on(client: TestClient, interview: dict[str, Any]) -> Any:
    return client.post(f"/api/full-interviews/{interview['id']}/next")


def test_there_is_no_interview_without_anything_to_ask(client: TestClient) -> None:
    refused = client.post("/api/full-interviews")
    assert refused.status_code == 409
    assert refused.json()["detail"].startswith("There is nothing to interview you on yet")
    assert client.get("/api/full-interviews").json() == []


def test_an_interview_goes_through_its_parts_and_reports_each(
    client: TestClient, sessions: Sessions, upload_dir: Path, track: Path
) -> None:
    worker = make_worker(
        sessions,
        upload_dir,
        {"stage": "requirements", "message": "About 100 million a month.", "done": False},
        SCORECARD,
    )
    interview = start(client)
    coding, design = interview["parts"]
    assert (interview["status"], interview["current"]) == ("under_way", 0)
    assert (coding["kind"], coding["label"], coding["title"], coding["minutes"]) == (
        "coding",
        "Coding",
        "Double it",
        25,
    )
    assert coding["target_id"] == problem(client)["id"] and coding["started_at"]
    assert (coding["rating"], coding["lines"]) == (None, [])
    # The design interview doesn't exist until its clock starts.
    assert (design["kind"], design["title"]) == ("design", "A URL shortener")
    assert (design["target_id"], design["started_at"]) == (None, None)

    detail = problem(client)
    submit(client, detail, code="def double(n):\n    return n\n", outcome="failed", passed=1)
    assert get(client, interview)["parts"][0]["lines"] == [
        "Not solved: 1 of 4 checks passed on your best submission."
    ]
    submit(client, detail)
    solved = get(client, interview)["parts"][0]
    assert (solved["rating"], solved["lines"]) == (
        "strong",
        ["Solved in 1 minute, on submission 2: all 4 checks passed."],
    )

    second = move_on(client, interview).json()
    assert second["current"] == 1 and second["parts"][0]["ended_at"]
    mock_id = second["parts"][1]["target_id"]
    mock = client.get(f"/api/mock-interviews/{mock_id}").json()
    assert mock["turns"][0]["text"].startswith("Let's design a URL shortener.")

    said = client.post(f"/api/mock-interviews/{mock_id}/turns", json={"text": "How many links?"})
    assert said.status_code == 202
    waiting = move_on(client, interview)  # the interviewer is still writing
    assert (waiting.status_code, waiting.json()["detail"]) == (
        409,
        "Wait for the interviewer's reply first.",
    )
    assert worker.run_next()

    over = move_on(client, interview).json()
    assert (over["status"], over["current"], over["pending"]) == ("done", None, True)
    assert over["parts"][1]["lines"] == ["Your scorecard is being written."]
    assert over["focus_next"] is None  # not before every part is rated
    assert worker.run_next()  # the scorecard

    report = get(client, interview)
    assert report["pending"] is False
    assert [(p["kind"], p["rating"]) for p in report["parts"]] == [
        ("coding", "strong"),
        ("design", "solid"),
    ]
    assert report["parts"][1]["lines"] == ["A careful start.", "Next: Estimates"]
    assert report["focus_next"].startswith("System design was the weakest part.")
    assert move_on(client, interview).status_code == 409  # it is over
    assert [r["id"] for r in client.get("/api/full-interviews").json()] == [interview["id"]]


def test_a_new_interview_drops_an_untouched_one_and_closes_one_that_was_begun(
    client: TestClient, track: Path
) -> None:
    first = start(client)
    second = start(client)  # nothing was done in the first: started by mistake

    assert client.get(f"/api/full-interviews/{first['id']}").status_code == 404
    assert [r["id"] for r in client.get("/api/full-interviews").json()] == [second["id"]]

    submit(client, problem(client), outcome="failed", passed=1)
    third = start(client)

    closed = get(client, second)
    assert (closed["status"], closed["current"]) == ("done", None)
    coding, design = closed["parts"]
    assert (coding["rating"], coding["lines"]) == (
        "needs_work",
        ["Not solved: 1 of 4 checks passed on your best submission."],
    )
    assert (design["started_at"], design["rating"], design["lines"]) == (None, None, [])
    assert closed["focus_next"].startswith("Coding was the weakest part.")
    latest, older = client.get("/api/full-interviews").json()
    assert (latest["id"], older["id"]) == (third["id"], second["id"])


def test_parts_gone_through_with_nothing_done_need_work(client: TestClient, track: Path) -> None:
    interview = start(client)

    move_on(client, interview)
    done = move_on(client, interview).json()  # the design part, without a word said
    coding, design = done["parts"]
    assert (coding["rating"], coding["lines"]) == ("needs_work", ["No code was submitted."])
    assert design["lines"] == ["You didn't answer the interviewer."]
    # Gone through to the end, so it stays on record when the next one starts.
    start(client)
    assert len(client.get("/api/full-interviews").json()) == 2


def test_the_last_part_is_about_your_own_work_when_there_is_a_round(
    client: TestClient, interview_worker: Worker, lecture: Path
) -> None:
    space_id, document_id = about_you(client, interview_worker, lecture)
    set_id = start_round(client, space_id, document_id).json()["id"]
    assert interview_worker.run_next()
    (item,) = client.get(f"/api/sets/{set_id}").json()["items"]

    interview = start(client)
    (part,) = interview["parts"]
    assert (part["kind"], part["label"], part["title"], part["target_id"]) == (
        "behavioral",
        "About you",
        "Interview round 1",
        set_id,
    )

    client.post(f"/api/questions/{item['id']}/responses", json={"text": "I used a VPC."})
    waiting = get(client, interview)["parts"][0]
    assert (waiting["pending"], waiting["lines"]) == (
        True,
        ["1 of 1 questions answered.", "Feedback is still being written."],
    )
    assert interview_worker.run_next()

    done = move_on(client, interview).json()
    assert (done["status"], done["pending"]) == ("done", False)
    assert (done["parts"][0]["rating"], done["parts"][0]["lines"]) == (
        "solid",
        ["1 of 1 questions answered: 1 solid."],
    )
    assert done["focus_next"].startswith("About you was the weakest part. Next: retake the round")


def test_questions_skipped_with_time_left_count_against_the_round(
    client: TestClient, sessions: Sessions, interview_worker: Worker, lecture: Path
) -> None:
    space_id, document_id = about_you(client, interview_worker, lecture)
    set_id = start_round(client, space_id, document_id).json()["id"]
    assert interview_worker.run_next()
    (item,) = client.get(f"/api/sets/{set_id}").json()["items"]
    with sessions.begin() as session:  # a second question in the round, never answered
        asked = session.get(QuestionRecord, uuid.UUID(item["id"]))
        assert asked is not None
        session.add(
            QuestionRecord(
                set_id=asked.set_id, document_id=asked.document_id, position=1, data=asked.data
            )
        )

    interview = start(client)
    client.post(f"/api/questions/{item['id']}/responses", json={"text": "I used a VPC."})
    assert interview_worker.run_next()
    under_way = get(client, interview)["parts"][0]
    # Not held against the round while its clock is still running.
    assert (under_way["rating"], under_way["lines"]) == (
        "solid",
        ["1 of 2 questions answered: 1 solid."],
    )

    done = move_on(client, interview).json()
    assert (done["parts"][0]["rating"], done["parts"][0]["lines"]) == (
        "needs_work",
        [
            "1 of 2 questions answered: 1 solid.",
            "1 question was skipped with time left, and counted as needs work.",
        ],
    )


def test_an_untouched_design_part_takes_its_interview_with_it(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    (track_dir / "interviews.toml").write_text(INTERVIEWS)
    load(sessions, track_dir)  # no coding problem: the design part comes first
    first = start(client)
    (design,) = first["parts"]
    assert client.get(f"/api/mock-interviews/{design['target_id']}").status_code == 200

    second = start(client)

    assert client.get(f"/api/mock-interviews/{design['target_id']}").status_code == 404
    assert second["parts"][0]["target_id"] != design["target_id"]
    assert [r["id"] for r in client.get("/api/full-interviews").json()] == [second["id"]]
