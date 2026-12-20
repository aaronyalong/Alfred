import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from alfred import today
from alfred.db.models import (
    CodeSubmission,
    CodingProblemRecord,
    MockInterview,
    MockStatus,
    Outcome,
)
from alfred.db.session import Sessions
from alfred.worker import Worker
from tests.test_coding import GOOD, write
from tests.web.test_api import ready_set
from tests.web.test_drills import drills, load
from tests.web.test_interviews import about_you, start_round
from tests.web.test_mixes import MISS, WRITES, answer, bank, two_topics
from tests.web.test_mock_interviews import INTERVIEWS

pytest_plugins = ["tests.web.test_interviews"]  # its fake interviewer, for the round test

LONG_AGO = "2020-01-01T00:00:00Z"
TOMORROW = (datetime.now(UTC) + timedelta(days=1)).isoformat()


def plan(client: TestClient, since: str = LONG_AGO) -> dict[str, Any]:
    response = client.get("/api/today", params={"since": since})
    assert response.status_code == 200
    return response.json()


def step(client: TestClient, kind: str, since: str = LONG_AGO) -> dict[str, Any] | None:
    return next((s for s in plan(client, since)["steps"] if s["kind"] in kind.split("|")), None)


def test_with_nothing_loaded_there_is_no_plan(client: TestClient) -> None:
    assert plan(client) == {
        "steps": [],
        "tracks": [],
        "weak_spots": [],
        "activity": [0] * today.ACTIVITY_DAYS,
        "streak": 0,
    }
    assert client.get("/api/today").status_code == 200  # `since` is optional


def test_a_track_not_started_begins_with_its_first_topic(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)

    (only,) = plan(client)["steps"]
    assert only == {
        "kind": "topic",
        "title": "Start System design: Caching",
        "reason": "2 questions from the bank. Read the notes first if the topic is new.",
        "space_id": space["id"],
        "target_id": bank(space, "Caching"),
        "problem_id": None,
        "preview": None,
        "uses_credit": False,
        "done_today": False,
    }
    (track,) = plan(client)["tracks"]
    assert (track["name"], track["topics"]) == ("System design", 2)
    assert (track["questions"], track["answered"], track["right"]) == (4, 0, 0)


def test_missed_questions_come_first_then_the_rest_then_a_refresher(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)
    caching, basics = bank(space, "Caching"), bank(space, "Basics")

    answer(client, caching, {MISS: False})
    quiz = step(client, "mix")
    assert quiz and quiz["title"] == "A mixed set in System design"
    assert quiz["reason"] == "1 question you missed last time comes back first."
    assert quiz["done_today"] is True
    assert step(client, "mix", since=TOMORROW)["done_today"] is False  # type: ignore[index]

    answer(client, caching, {MISS: True})
    quiz = step(client, "mix")
    assert quiz and quiz["reason"] == (
        "You've answered 1 of 4 questions here. New ones next, a few from each topic."
    )

    answer(client, caching, {WRITES: True})
    answer(client, basics, {MISS: True, WRITES: True})
    quiz = step(client, "mix")
    assert quiz and quiz["title"] == "A refresher in System design"
    (track,) = plan(client)["tracks"]
    assert (track["answered"], track["right"]) == (4, 4)


def test_right_answers_come_back_on_a_schedule(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)
    for topic in ("Caching", "Basics"):
        answer(client, bank(space, topic), {MISS: True, WRITES: True})

    def quiz(days: int) -> today.Step:
        with sessions() as session:
            at = datetime.now(UTC) + timedelta(days=days)
            found = today.today(session, at, at=at)
            due[days] = found.tracks[0].due
            return next(s for s in found.steps if s.kind == "mix")

    due: dict[int, int] = {}

    # Right today: nothing is due, and the plan says when the next one is.
    assert quiz(0).reason == (
        "Nothing is due today: the next question comes back tomorrow. "
        "This brings the soonest ones forward."
    )
    assert quiz(1).reason == "4 questions you got right a while ago are due again."
    assert due == {0: 0, 1: 4}

    # Right again a day later would wait three days; a miss is due at once.
    answer(client, bank(space, "Caching"), {MISS: False})
    assert quiz(0).reason == "1 question you missed last time comes back first."
    assert quiz(2).reason == (
        "1 question you missed last time and 3 you got right a while ago are due."
    )


def test_a_course_joins_the_plan_only_when_its_questions_are_due(
    client: TestClient, worker: Worker, lecture: Path
) -> None:
    practice = ready_set(client, worker, lecture)
    assert step(client, "course") is None  # nothing answered: courses aren't pushed
    assert client.get(f"/api/spaces/{practice['space_id']}").json()["review"] == {
        "questions": 2,
        "answered": 0,
        "due": 0,
    }

    first, second = practice["items"]
    wrong = (first["answer"] + 1) % 4
    answers = [
        {"question_id": first["id"], "answer": wrong},
        {"question_id": second["id"], "answer": second["answer"]},
    ]
    client.post(f"/api/sets/{practice['id']}/attempts", json={"answers": answers})

    course = step(client, "course")
    assert course and course["title"] == "Review Cloud Computing"
    assert course["reason"] == "1 question you missed last time comes back first."
    assert (course["space_id"], course["done_today"]) == (practice["space_id"], True)
    assert step(client, "course", since=TOMORROW)["done_today"] is False  # type: ignore[index]
    assert client.get(f"/api/spaces/{practice['space_id']}").json()["review"]["due"] == 1


def test_a_tracks_page_gets_each_topics_strength(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)
    answer(client, bank(space, "Caching"), {MISS: False, WRITES: True})

    caching, basics = drills(client)["strengths"]
    assert caching == {
        "document_id": space["documents"][0]["id"],
        "questions": 2,
        "answered": 2,
        "right": 1,
        "due": 1,  # the miss; the right answer waits a day
    }
    assert (basics["questions"], basics["answered"], basics["due"]) == (2, 0, 0)
    assert drills(client)["review"] == {"questions": 4, "answered": 2, "due": 1}


def test_coding_suggests_the_problem_being_tried_until_it_is_solved(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    write(track_dir, "double", GOOD)
    write(track_dir, "triple", GOOD.replace("Double it", "Triple it"))
    with (track_dir / "track.toml").open("a") as f:
        f.write('coding = ["double", "triple"]\n')
    load(sessions, track_dir)
    double, triple = drills(client)["coding"]

    coding = step(client, "coding")
    assert coding and (coding["title"], coding["target_id"]) == ("Double it", double["id"])
    assert coding["reason"] == "Hashing, easy. 0 of 2 solved so far."
    assert coding["preview"] == "def double(n):"
    assert coding["done_today"] is False

    def submit(problem: dict[str, Any], outcome: str, passed: int) -> None:
        body = {"code": "def double(n): ...", "outcome": outcome, "passed": passed, "total": 4}
        assert client.post(f"/api/coding/{problem['id']}/submissions", json=body).status_code == 201

    submit(triple, "failed", 1)
    coding = step(client, "coding")
    assert coding and coding["title"] == "Triple it"
    assert coding["reason"] == "Hashing, easy. You tried it and haven't solved it yet."
    assert coding["done_today"] is True

    submit(triple, "passed", 4)
    assert step(client, "coding")["title"] == "Double it"  # type: ignore[index]
    submit(double, "passed", 4)
    assert step(client, "coding") is None
    assert plan(client)["tracks"][0]["coding_solved"] == 2
    assert [p["due_again"] for p in drills(client)["coding"]] == [False, False]


def test_a_solved_problem_comes_back_after_a_week_then_after_a_month(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    write(track_dir, "double", GOOD)
    write(track_dir, "triple", GOOD.replace("Double it", "Triple it"))
    with (track_dir / "track.toml").open("a") as f:
        f.write('coding = ["double", "triple"]\n')
    load(sessions, track_dir)
    double, _ = drills(client)["coding"]
    start = datetime.now(UTC)

    def coding(days: int) -> str:
        with sessions() as session:
            at = start + timedelta(days=days)
            found = next(s for s in today.today(session, at, at=at).steps if s.kind == "coding")
            return f"{found.title}: {found.reason}"

    def solve(days: int) -> None:
        with sessions.begin() as session:
            record = session.get(CodingProblemRecord, uuid.UUID(double["id"]))
            assert record
            record.submissions.append(
                CodeSubmission(
                    code="x",
                    outcome=Outcome.PASSED,
                    passed=4,
                    total=4,
                    created_at=start + timedelta(days=days),
                )
            )

    solve(0)
    assert coding(6) == "Triple it: Hashing, easy. 1 of 2 solved so far."
    # A week on, the solved problem comes before the one never tried.
    assert coding(8) == (
        "Double it: Hashing, easy. You solved it 8 days ago. Solve it again from the starter code."
    )
    with sessions() as session:
        record = session.get(CodingProblemRecord, uuid.UUID(double["id"]))
        assert record
        assert not today.due_again(record, start + timedelta(days=6))
        assert today.due_again(record, start + timedelta(days=7))

    solve(8)  # solved a second time: next due a month later
    assert coding(20).startswith("Triple it")
    assert coding(37).startswith("Triple it")
    assert coding(38).startswith("Double it: Hashing, easy. You solved it 30 days ago.")


def test_a_mock_interview_is_suggested_weekly_and_one_under_way_comes_first(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    (track_dir / "interviews.toml").write_text(INTERVIEWS)
    load(sessions, track_dir)
    space = drills(client)

    mock = step(client, "mock")
    assert mock and mock["title"] == "A mock interview: A URL shortener"
    assert (mock["reason"], mock["problem_id"]) == ("You haven't taken one yet.", "url-shortener")
    assert (mock["uses_credit"], mock["done_today"]) == (True, False)

    started = client.post(
        f"/api/spaces/{space['id']}/mock-interviews", json={"problem_id": "url-shortener"}
    ).json()
    mock = step(client, "mock|continue_mock")
    assert mock and mock["kind"] == "continue_mock"
    assert mock["title"] == "Finish your mock interview: A URL shortener"
    assert mock["reason"] == "You're at requirements, stage 1 of 7."
    assert mock["target_id"] == started["id"]

    with sessions.begin() as session:
        session.scalars(select(MockInterview)).one().status = MockStatus.DONE
    assert step(client, "mock|continue_mock") is None  # one this week is enough
    assert plan(client)["tracks"][0]["mocks_done"] == 1

    with sessions() as session:
        later = today.today(session, datetime.now(UTC), at=datetime.now(UTC) + timedelta(days=8))
    (mock_step,) = [s for s in later.steps if s.kind is today.StepKind.MOCK]
    assert mock_step.reason == "Your last one was 8 days ago."


def test_an_unfinished_interview_from_long_ago_is_not_brought_up_forever(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    (track_dir / "interviews.toml").write_text(INTERVIEWS)
    load(sessions, track_dir)
    space = drills(client)
    client.post(f"/api/spaces/{space['id']}/mock-interviews", json={"problem_id": "url-shortener"})

    with sessions() as session:
        later = today.today(session, datetime.now(UTC), at=datetime.now(UTC) + timedelta(days=9))
    assert [s.kind for s in later.steps if "mock" in s.kind] == [today.StepKind.MOCK]


def test_an_about_you_round_is_started_then_retaken_until_it_is_strong(
    client: TestClient, interview_worker: Worker, lecture: Path
) -> None:
    space_id, document_id = about_you(client, interview_worker, lecture)
    assert step(client, "round") is None  # no round yet

    set_id = start_round(client, space_id, document_id).json()["id"]
    assert interview_worker.run_next()
    round_step = step(client, "round")
    assert round_step and round_step["title"] == "Start your round: Interview round 1"
    assert round_step["reason"] == "1 question about your own work."
    assert (round_step["target_id"], round_step["uses_credit"]) == (set_id, True)

    (item,) = client.get(f"/api/sets/{set_id}").json()["items"]

    def say(text: str) -> None:
        client.post(f"/api/questions/{item['id']}/responses", json={"text": text})
        assert interview_worker.run_next()

    def in_days(days: int) -> today.Step | None:
        with interview_worker.sessions() as session:
            at = datetime.now(UTC) + timedelta(days=days)
            steps = today.today(session, at, at=at).steps
            return next((s for s in steps if s.kind == "round"), None)

    say("I used a VPC.")  # rated solid: due again in three days
    assert step(client, "round") is None
    assert in_days(2) is None
    round_step = in_days(3)
    assert round_step and round_step.title == "Retake your round: Interview round 1"
    assert round_step.reason.startswith("1 answer is due again.")

    say("I used a VPC: a logically isolated section of the AWS cloud.")  # strong: in a month
    assert in_days(3) is None
    assert in_days(29) is None
    assert in_days(30) is not None


def day_began(hours_from_now: int) -> str:
    return (datetime.now(UTC) + timedelta(hours=hours_from_now)).isoformat()


def test_activity_is_counted_per_day_and_a_streak_survives_until_a_day_is_missed(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)
    assert plan(client)["streak"] == 0

    answer(client, bank(space, "Caching"), {MISS: True})
    answer(client, bank(space, "Basics"), {MISS: True})
    now = plan(client, since=day_began(-12))
    assert (now["activity"][-1], sum(now["activity"]), now["streak"]) == (2, 2, 1)

    # Tomorrow, before any practice: yesterday still counts. A day later, the streak is gone.
    tomorrow = plan(client, since=day_began(12))
    assert (tomorrow["activity"][-2:], tomorrow["streak"]) == ([2, 0], 1)
    assert plan(client, since=day_began(36))["streak"] == 0


def test_weak_spots_are_the_topics_with_the_lowest_share_right(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)
    assert plan(client)["weak_spots"] == []

    answer(client, bank(space, "Caching"), {MISS: False, WRITES: True})
    answer(client, bank(space, "Basics"), {MISS: False, WRITES: False})
    spots = plan(client)["weak_spots"]
    assert [(s["topic"], s["right"], s["answered"]) for s in spots] == [
        ("Basics", 0, 2),
        ("Caching", 1, 2),
    ]
    assert spots[0]["track"] == "System design" and spots[0]["space_id"] == space["id"]

    answer(client, bank(space, "Basics"), {MISS: True, WRITES: True})
    assert [s["topic"] for s in plan(client)["weak_spots"]] == ["Caching"]
