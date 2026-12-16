import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from alfred.db.session import Sessions
from alfred.drills import Track, load_track, sync
from alfred.ingest import Engine
from alfred.questions.generate import Generator
from alfred.worker import Worker
from tests.fake_claude import FakeClaude
from tests.test_drills import BANK, write_topic
from tests.web.test_api import PDF


@pytest.fixture
def track_dir(tmp_path: Path) -> Path:
    folder = write_topic(tmp_path / "tracks" / "system-design")
    (folder / "track.toml").write_text('name = "System design"\ntopics = ["caching"]\n')
    return folder


def load(sessions: Sessions, folder: Path) -> Track:
    track = load_track(folder)
    with sessions.begin() as session:
        sync(session, [track])
    return track


def drills(client: TestClient) -> dict[str, Any]:
    (space,) = client.get("/api/spaces", params={"kind": "drills"}).json()
    return client.get(f"/api/spaces/{space['id']}").json()


def test_a_track_is_a_space_with_notes_and_a_ready_bank(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, track_dir)

    space = drills(client)
    assert (space["kind"], space["name"]) == ("drills", "System design")
    (notes,) = space["documents"]
    assert (notes["name"], notes["status"], notes["format"], notes["pages"], notes["topics"]) == (
        "Caching",
        "ready",
        "markdown",
        2,
        2,
    )
    (bank,) = space["sets"]
    assert (bank["origin"], bank["status"], bank["questions"], bank["format"]) == (
        "bank",
        "ready",
        2,
        "mixed",
    )
    assert bank["document_ids"] == [notes["id"]]
    items = client.get(f"/api/sets/{bank['id']}").json()["items"]
    assert [i["question"] for i in items] == [
        "What happens on a cache miss in cache-aside?",
        "Write-through writes to the cache only.",
    ]
    assert items[0]["source"]["quote"] == "on a miss, loads from the database"


def test_loading_again_updates_the_bank_in_place_and_keeps_scores(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, track_dir)
    bank = drills(client)["sets"][0]
    items = client.get(f"/api/sets/{bank['id']}").json()["items"]
    answers = [
        {"question_id": items[0]["id"], "answer": 0},
        {"question_id": items[1]["id"], "answer": False},
    ]
    assert (
        client.post(f"/api/sets/{bank['id']}/attempts", json={"answers": answers}).status_code
        == 201
    )

    # One question is reworded, the other removed, and a new one added.
    edited = BANK.replace("What happens on a cache miss", "In cache-aside, what happens on a miss")
    edited = edited[: edited.index('[[questions]]\nid = "writes"')] + BANK[
        BANK.index('[[questions]]\nid = "writes"') :
    ].replace('id = "writes"', 'id = "writes-2"')
    write_topic(track_dir, bank=edited)
    load(sessions, track_dir)

    (again,) = drills(client)["sets"]
    assert again["id"] == bank["id"]
    assert again["last_score"] == {"correct": 2, "total": 2}  # the attempt is kept
    after = client.get(f"/api/sets/{bank['id']}").json()["items"]
    assert after[0]["id"] == items[0]["id"]  # same question, so its answers stay
    assert after[0]["question"].startswith("In cache-aside, what happens on a miss")
    assert after[1]["id"] != items[1]["id"]


def test_a_removed_track_is_removed_with_everything_in_it(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, track_dir)
    with sessions.begin() as session:
        sync(session, [])

    assert client.get("/api/spaces", params={"kind": "drills"}).json() == []


def test_drills_are_built_in_so_the_api_cant_change_them(
    client: TestClient, sessions: Sessions, track_dir: Path, lecture: Path
) -> None:
    load(sessions, track_dir)
    space_id = drills(client)["id"]

    created = client.post("/api/spaces", json={"name": "Mine", "kind": "drills"})
    assert created.status_code == 422
    with lecture.open("rb") as f:
        upload = client.post(f"/api/spaces/{space_id}/documents", files={"file": ("x.pdf", f, PDF)})
    assert upload.status_code == 409
    imported = client.post(
        f"/api/spaces/{space_id}/imports", json={"kind": "github", "source": "octocat"}
    )
    assert imported.status_code == 409
    assert client.delete(f"/api/spaces/{space_id}").status_code == 409


def test_claude_can_write_new_questions_from_the_notes(
    client: TestClient, sessions: Sessions, track_dir: Path, upload_dir: Path
) -> None:
    load(sessions, track_dir)
    space = drills(client)
    new = {
        "multiple_choice": [],
        "true_false": [
            {
                "statement": "Cache-aside loads from the database on a miss.",
                "answer": True,
                "page": 1,
                "quote": "on a miss, loads from the database",
                "explanation": "That is what cache-aside does.",
                "bloom": "remember",
                "topic_ids": ["cache-aside"],
            }
        ],
    }
    claude = FakeClaude(json.dumps(new))  # the notes' topics are stored: no topic map call
    worker = Worker(
        sessions,
        upload_dir,
        engine=Engine.BASELINE,
        make_generator=lambda: Generator(claude.client),
    )

    created = client.post(
        f"/api/spaces/{space['id']}/sets",
        json={"document_ids": [space["documents"][0]["id"]], "count": 1, "format": "true_false"},
    )
    assert created.status_code == 202
    assert worker.run_next()

    written = client.get(f"/api/sets/{created.json()['id']}").json()
    assert (written["origin"], written["status"], written["questions"]) == ("generated", "ready", 1)
    (request,) = claude.requests
    # The bank's questions are shown as already asked, so new ones cover other ground.
    already = [
        b["text"] for b in request["messages"][0]["content"] if "<already_asked>" in b["text"]
    ]
    assert len(already) == 1
    assert "- What happens on a cache miss in cache-aside?" in already[0]


def test_topics_appear_in_the_order_of_track_toml_even_when_added_later(
    client: TestClient, sessions: Sessions, track_dir: Path
) -> None:
    load(sessions, track_dir)
    notes = (track_dir / "caching.md").read_text().replace("# Caching", "# Basics", 1)
    (track_dir / "basics.md").write_text(notes)
    (track_dir / "basics.toml").write_text((track_dir / "caching.toml").read_text())
    (track_dir / "track.toml").write_text(
        'name = "System design"\ntopics = ["basics", "caching"]\n'
    )
    load(sessions, track_dir)

    space = drills(client)
    assert [d["name"] for d in space["documents"]] == ["Basics", "Caching"]
