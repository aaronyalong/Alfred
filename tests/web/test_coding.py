from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from alfred.db.session import Sessions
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
