import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from alfred.db.session import Sessions
from alfred.ingest import Engine
from alfred.questions.ask import Tutor
from alfred.worker import Worker
from tests.fake_claude import FakeClaude
from tests.web.test_drills import drills, load
from tests.web.test_mixes import bank, items, mix

QUOTE = "on a miss, loads from the database"


def asking(sessions: Sessions, upload_dir: Path, *replies: dict[str, Any] | str) -> Any:
    claude = FakeClaude(
        *(r if isinstance(r, str) else json.dumps(r) for r in replies), model="claude-haiku-5-5"
    )
    worker = Worker(
        sessions, upload_dir, engine=Engine.BASELINE, make_tutor=lambda: Tutor(claude.client)
    )
    return worker, claude


def question(client: TestClient) -> dict[str, Any]:
    space = drills(client)
    return items(client, bank(space, "Caching"))[0]


def test_alfred_answers_from_the_notes_and_points_to_them(
    client: TestClient, sessions: Sessions, upload_dir: Path, track_dir: Path
) -> None:
    load(sessions, track_dir)
    item = question(client)
    page = item["source"]["page"]
    worker, claude = asking(
        sessions,
        upload_dir,
        {
            "answer": " The app reads the database, then fills the cache. ",
            "page": page,
            "quote": QUOTE,
        },
        {"answer": "Stale data, until the entry expires.", "page": 0, "quote": ""},
    )
    url = f"/api/questions/{item['id']}/asks"

    sent = client.post(url, json={"text": "  Why does the app do the loading?  "})
    assert sent.status_code == 202
    assert (sent.json()["status"], sent.json()["text"]) == (
        "queued",
        "Why does the app do the loading?",
    )
    assert worker.run_next()

    (first,) = client.get(url).json()
    assert (first["status"], first["answer"]) == (
        "ready",
        "The app reads the database, then fills the cache.",
    )
    assert first["source"] == {
        "document_name": "Caching",
        "unit": item["source"]["unit"],
        "page": page,
        "quote": QUOTE,
    }
    request = claude.requests[0]
    assert request["model"] == "claude-haiku-5-5"
    document, said = request["messages"][0]["content"]
    assert QUOTE in document["text"] and document["cache_control"] == {"type": "ephemeral"}
    assert "(correct) " in said["text"] and "Explanation:" in said["text"]
    assert "<student>Why does the app do the loading?</student>" in said["text"]

    # A second question sees the first exchange; an answer the notes don't cover has no source.
    client.post(url, json={"text": "And what can go wrong?"})
    assert worker.run_next()
    _, second = client.get(url).json()
    assert (second["answer"], second["source"], second["notes"]) == (
        "Stale data, until the entry expires.",
        None,
        [],
    )
    later = claude.requests[1]["messages"][0]["content"][1]["text"]
    assert "<earlier>" in later and "then fills the cache.</alfred>" in later


def test_a_quote_that_is_not_on_the_page_is_left_out_and_said_so(
    client: TestClient, sessions: Sessions, upload_dir: Path, track_dir: Path
) -> None:
    load(sessions, track_dir)
    item = question(client)
    worker, _ = asking(
        sessions,
        upload_dir,
        {
            "answer": "It always writes twice.",
            "page": 1,
            "quote": "the cache writes everything twice",
        },
    )
    url = f"/api/questions/{item['id']}/asks"
    client.post(url, json={"text": "Does it write twice?"})
    assert worker.run_next()

    (asked,) = client.get(url).json()
    assert (asked["answer"], asked["source"]) == ("It always writes twice.", None)
    assert asked["notes"][0].startswith(
        "I pointed to section 1, but the words I quoted aren't there"
    )


def test_a_copy_in_a_mixed_set_shares_the_questions_asked_about_the_original(
    client: TestClient, sessions: Sessions, upload_dir: Path, track_dir: Path
) -> None:
    load(sessions, track_dir)
    item = question(client)
    worker, _ = asking(sessions, upload_dir, {"answer": "Yes.", "page": 0, "quote": ""})
    client.post(f"/api/questions/{item['id']}/asks", json={"text": "Is this common?"})
    assert worker.run_next()

    mixed = mix(client, drills(client), 2)
    copy = next(i for i in items(client, mixed["id"]) if i["question"] == item["question"])
    assert copy["id"] != item["id"]
    assert [a["answer"] for a in client.get(f"/api/questions/{copy['id']}/asks").json()] == ["Yes."]


def test_a_failed_answer_says_so_and_bad_requests_are_refused(
    client: TestClient, sessions: Sessions, upload_dir: Path, track_dir: Path
) -> None:
    load(sessions, track_dir)
    item = question(client)
    worker, _ = asking(sessions, upload_dir, "not json")
    url = f"/api/questions/{item['id']}/asks"
    client.post(url, json={"text": "Why?"})
    assert worker.run_next()
    (failed,) = client.get(url).json()
    assert failed["status"] == "failed" and failed["error"] and failed["answer"] is None

    assert client.post(url, json={"text": "   "}).status_code == 422
    assert client.post(url, json={"text": "x" * 1001}).status_code == 422
    assert client.get("/api/questions/" + "0" * 32 + "/asks").status_code == 404
