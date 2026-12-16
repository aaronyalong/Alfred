from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from alfred.db.session import Sessions
from tests.test_drills import BANK
from tests.web.test_drills import drills, load

MISS = "What happens on a cache miss in cache-aside?"
WRITES = "Write-through writes to the cache only."


def two_topics(track_dir: Path) -> Path:
    """The test track with a second topic, Basics, holding the same two questions."""
    notes = (track_dir / "caching.md").read_text().replace("# Caching", "# Basics", 1)
    (track_dir / "basics.md").write_text(notes)
    (track_dir / "basics.toml").write_text((track_dir / "caching.toml").read_text())
    (track_dir / "track.toml").write_text(
        'name = "System design"\ntopics = ["caching", "basics"]\n'
    )
    return track_dir


def items(client: TestClient, set_id: str) -> list[dict[str, Any]]:
    return client.get(f"/api/sets/{set_id}").json()["items"]


def answer(client: TestClient, set_id: str, right: dict[str, bool]) -> None:
    """Answers the set's questions named in `right`, rightly or wrongly; skips the rest."""
    answers = []
    for item in items(client, set_id):
        if item["question"] in right:
            correct = item["answer"]
            wrong = (correct + 1) % 4 if item["type"] == "multiple_choice" else not correct
            answers.append(
                {"question_id": item["id"], "answer": correct if right[item["question"]] else wrong}
            )
    assert client.post(f"/api/sets/{set_id}/attempts", json={"answers": answers}).status_code == 201


def bank(space: dict[str, Any], topic: str) -> str:
    notes = next(d["id"] for d in space["documents"] if d["name"] == topic)
    return next(
        s["id"] for s in space["sets"] if s["origin"] == "bank" and s["document_ids"] == [notes]
    )


def mix(client: TestClient, space: dict[str, Any], count: int) -> dict[str, Any]:
    response = client.post(f"/api/spaces/{space['id']}/mixes", json={"count": count})
    assert response.status_code == 201
    return response.json()


def test_a_mix_is_ready_at_once_and_free(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)

    made = mix(client, space, 10)

    assert (made["origin"], made["status"], made["questions"], made["name"]) == (
        "mix",
        "ready",
        4,
        "Mixed set 1",
    )
    assert made["format"] == "mixed"
    assert sorted(made["document_ids"]) == sorted(d["id"] for d in space["documents"])
    assert mix(client, space, 10)["name"] == "Mixed set 2"


def test_questions_answered_wrong_come_back_first(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)
    answer(client, bank(space, "Caching"), {MISS: False, WRITES: True})

    (only,) = items(client, mix(client, space, 1)["id"])

    assert (only["question"], only["source"]["document_name"]) == (MISS, "Caching")


def test_an_answer_to_a_copy_counts_for_the_original(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)
    answer(client, bank(space, "Caching"), {MISS: False, WRITES: True})
    retry = mix(client, space, 1)["id"]
    answer(client, retry, {MISS: True})

    # Both Caching questions are now answered right, so new ones from Basics come next.
    picked = items(client, mix(client, space, 2)["id"])

    assert {i["source"]["document_name"] for i in picked} == {"Basics"}


def test_skipped_questions_dont_count_as_answered(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, two_topics(track_dir))
    space = drills(client)
    answer(client, bank(space, "Caching"), {})  # submitted with nothing answered
    answer(client, bank(space, "Basics"), {MISS: True, WRITES: True})

    picked = items(client, mix(client, space, 2)["id"])

    assert {i["source"]["document_name"] for i in picked} == {"Caching"}


def test_mixes_are_not_mixed_again(client: TestClient, sessions: Sessions, track_dir: Path) -> None:
    load(sessions, track_dir)
    space = drills(client)
    mix(client, space, 10)

    assert mix(client, space, 10)["questions"] == 2


def test_a_mix_outlives_a_question_removed_from_the_bank(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, track_dir)
    space = drills(client)
    made = mix(client, space, 10)["id"]
    (track_dir / "caching.toml").write_text(BANK.split("\n\n[[questions]]")[0])  # only the first
    load(sessions, track_dir)

    assert len(items(client, made)) == 2  # the copies stay, as asked at the time
    assert mix(client, space, 10)["questions"] == 1


def test_a_space_without_quiz_questions_has_nothing_to_mix(client: TestClient) -> None:
    space = client.post("/api/spaces", json={"name": "Empty", "kind": "course"}).json()

    response = client.post(f"/api/spaces/{space['id']}/mixes", json={})

    assert response.status_code == 409
    assert response.json()["detail"] == "There are no quiz questions to mix yet."
