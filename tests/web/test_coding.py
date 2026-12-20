import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from alfred.coding.review import Reviewer
from alfred.db.session import Sessions
from alfred.ingest import Engine
from alfred.worker import Worker
from tests.fake_claude import FakeClaude
from tests.test_coding import GOOD, SPEED, TREE_PROBLEM, write
from tests.web.test_drills import drills, load


@pytest.fixture
def track(sessions: Sessions, track_dir: Path) -> Path:
    write(track_dir, "double", GOOD)
    with (track_dir / "track.toml").open("a") as f:
        f.write('coding = ["double"]\n')
    load(sessions, track_dir)
    return track_dir


def problem(client: TestClient) -> dict[str, Any]:
    (summary,) = drills(client)["coding"]
    return client.get(f"/api/coding/{summary['id']}").json()


def submit(client: TestClient, detail: dict[str, Any], **body: Any) -> Any:
    fields = {"code": "def double(n):\n    return n * 2\n", "outcome": "passed", "passed": 4}
    return client.post(
        f"/api/coding/{detail['id']}/submissions", json={**fields, "total": 4, **body}
    )


def test_a_tracks_coding_problems_are_listed_and_served(client: TestClient, track: Path) -> None:
    (summary,) = drills(client)["coding"]
    assert summary["title"] == "Double it"
    assert (summary["pattern"], summary["pattern_label"]) == ("hashing", "Hashing")
    assert (summary["submissions"], summary["solved"]) == (0, False)

    detail = problem(client)
    assert detail["space_name"] == "System design"
    assert detail["function"] == "double"
    assert detail["starter"] == "def double(n):\n    ...\n"
    assert [c["args"] for c in detail["examples"]] == [[1]]
    assert [c["expected"] for c in detail["tests"]] == [4, 6, 0]
    assert (detail["last_code"], detail["history"]) == (None, [])


def test_submissions_are_kept_and_solve_the_problem(client: TestClient, track: Path) -> None:
    detail = problem(client)
    wrong = submit(
        client, detail, code="def double(n):\n    return n\n", outcome="failed", passed=1
    )
    assert wrong.status_code == 201
    assert drills(client)["coding"][0]["solved"] is False

    assert submit(client, detail).status_code == 201
    (summary,) = drills(client)["coding"]
    assert (summary["submissions"], summary["solved"]) == (2, True)

    detail = problem(client)
    assert detail["last_code"] == "def double(n):\n    return n * 2\n"
    assert [(h["outcome"], h["passed"]) for h in detail["history"]] == [
        ("passed", 4),
        ("failed", 1),
    ]


@pytest.mark.parametrize(
    "body",
    [
        {"total": 3},  # not this problem's number of cases
        {"passed": 5},  # more than total
        {"outcome": "failed"},  # every case passed: that's "passed"
        {"outcome": "passed", "passed": 2},
        {"code": ""},
    ],
)
def test_inconsistent_submissions_are_refused(
    client: TestClient, track: Path, body: dict[str, Any]
) -> None:
    assert submit(client, problem(client), **body).status_code == 422


def test_a_problem_removed_from_the_files_goes_with_its_submissions(
    client: TestClient, sessions: Sessions, track: Path
) -> None:
    detail = problem(client)
    submit(client, detail)
    load(sessions, track)  # loading again keeps the problem and what was submitted
    assert drills(client)["coding"][0]["submissions"] == 1

    (track / "coding" / "double.toml").unlink()
    meta = (track / "track.toml").read_text().replace('coding = ["double"]\n', "")
    (track / "track.toml").write_text(meta)
    load(sessions, track)
    assert drills(client)["coding"] == []
    assert client.get(f"/api/coding/{detail['id']}").status_code == 404


def test_shapes_and_the_speed_test_are_served_and_counted(
    client: TestClient, sessions: Sessions, track: Path
) -> None:
    plain = problem(client)
    assert (plain["params"], plain["returns"], plain["speed"]) == ([], "plain", None)

    write(track, "double", TREE_PROBLEM + SPEED)
    load(sessions, track)
    detail = problem(client)
    assert (detail["params"], detail["returns"]) == (["tree"], "tree")
    assert detail["examples"][0]["args"] == [[1, None, 2]]
    assert detail["speed"] == {"note": "a big number", "make": "def make():\n    return [10**6]"}

    # The speed test is one more check: every case passing isn't the whole of it.
    assert submit(client, detail).status_code == 422
    assert submit(client, detail, total=5, outcome="timeout").status_code == 201
    assert drills(client)["coding"][0]["solved"] is False
    assert submit(client, detail, total=5, passed=5).status_code == 201
    assert drills(client)["coding"][0]["solved"] is True


REVIEW = {
    "summary": "One multiplication: nothing to speed up.",
    "time": "O(1)",
    "space": "O(1)",
    "optimal": True,
    "went_well": ["`double` says what it does.", " ", "One line.", "No branches.", "A fourth."],
    "to_improve": [],
}


def reviewing(sessions: Sessions, upload_dir: Path, *replies: str) -> tuple[Worker, FakeClaude]:
    claude = FakeClaude(*replies, model="claude-haiku-5-5")
    worker = Worker(
        sessions,
        upload_dir,
        engine=Engine.BASELINE,
        make_reviewer=lambda: Reviewer(claude.client),
    )
    return worker, claude


def test_alfred_reviews_a_submission_when_asked(
    client: TestClient, sessions: Sessions, upload_dir: Path, track: Path
) -> None:
    worker, claude = reviewing(sessions, upload_dir, json.dumps(REVIEW))
    sent = submit(client, problem(client)).json()
    assert (sent["review_status"], sent["review"]) == (None, None)
    assert not worker.run_next()  # a review is never automatic

    url = f"/api/coding/submissions/{sent['id']}"
    asked = client.post(f"{url}/review")
    assert (asked.status_code, asked.json()["review_status"]) == (202, "queued")
    assert worker.run_next()

    review = client.get(url).json()
    assert review["review_status"] == "ready"
    assert review["review"] == {
        "summary": "One multiplication: nothing to speed up.",
        "time": "O(1)",
        "space": "O(1)",
        "optimal": True,
        "went_well": ["`double` says what it does.", "One line.", "No branches."],  # 3 at most
        "to_improve": [],
        "notes": [],
    }
    assert problem(client)["history"][0]["review"]["time"] == "O(1)"

    (request,) = claude.requests
    assert request["model"] == "claude-haiku-5-5"
    said = request["messages"][0]["content"]
    assert "return n * 2" in said and "<reference" in said and "Every test passed" in said

    # Asking again changes nothing and costs nothing.
    assert client.post(f"{url}/review").json()["review_status"] == "ready"
    assert not worker.run_next()


def test_code_the_run_stopped_is_never_called_as_fast_as_the_reference(
    client: TestClient, sessions: Sessions, upload_dir: Path, track: Path
) -> None:
    worker, claude = reviewing(sessions, upload_dir, json.dumps(REVIEW))
    sent = submit(client, problem(client), outcome="timeout", passed=3).json()
    client.post(f"/api/coding/submissions/{sent['id']}/review")
    assert worker.run_next()

    review = client.get(f"/api/coding/submissions/{sent['id']}").json()["review"]
    assert review["optimal"] is False
    assert review["notes"][0].startswith("Your code was stopped for running too long")
    assert "stopped for running too long" in claude.requests[0]["messages"][0]["content"]


def test_a_failed_review_can_be_asked_for_again(
    client: TestClient, sessions: Sessions, upload_dir: Path, track: Path
) -> None:
    worker, _ = reviewing(sessions, upload_dir, "not json", json.dumps(REVIEW))
    sent = submit(client, problem(client)).json()
    url = f"/api/coding/submissions/{sent['id']}"
    client.post(f"{url}/review")
    assert worker.run_next()
    failed = client.get(url).json()
    assert failed["review_status"] == "failed" and failed["review_error"]

    assert client.post(f"{url}/review").json()["review_status"] == "queued"
    assert worker.run_next()
    done = client.get(url).json()
    assert (done["review_status"], done["review_error"]) == ("ready", None)
    assert client.post("/api/coding/submissions/" + "0" * 32 + "/review").status_code == 404
