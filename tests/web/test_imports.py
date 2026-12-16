import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from alfred.db.session import Sessions
from alfred.ingest import Engine
from alfred.questions.generate import Generator
from alfred.worker import Worker
from tests.fake_claude import FakeClaude
from tests.imports.fake_web import FakeWeb, html

TOPICS = {"topics": [{"id": "work", "name": "Work", "pages": [1]}]}

SITE = FakeWeb(
    {
        "https://sam.example": html(
            '<main><h1>Sam Rivera</h1><p>I build ledgers.</p><a href="/ledger/">Ledger</a></main>'
        ),
        "https://sam.example/ledger/": html(
            "<main><h1>Ledger</h1><h2>Key decisions</h2><p>An append-only event log.</p></main>"
        ),
    }
)


@pytest.fixture
def importer(sessions: Sessions, upload_dir: Path) -> Worker:
    """A worker on the fake web, whose model calls all answer with a topic map."""
    claude = FakeClaude(json.dumps(TOPICS))
    return Worker(
        sessions,
        upload_dir,
        engine=Engine.BASELINE,
        make_generator=lambda: Generator(claude.client),
        make_fetcher=SITE.fetcher,
    )


def personal_space(client: TestClient) -> str:
    response = client.post("/api/spaces", json={"name": "About you", "kind": "personal"})
    return response.json()["id"]


def start_import(client: TestClient, space_id: str, kind: str, source: str) -> Any:
    return client.post(f"/api/spaces/{space_id}/imports", json={"kind": kind, "source": source})


def run_all(worker: Worker) -> None:
    while worker.run_next():
        pass


def test_a_website_import_becomes_documents_read_like_uploads(
    client: TestClient, importer: Worker, upload_dir: Path
) -> None:
    space_id = personal_space(client)

    started = start_import(client, space_id, "website", " sam.example ")
    assert started.status_code == 202
    assert (started.json()["source"], started.json()["status"]) == ("https://sam.example", "queued")

    run_all(importer)

    space = client.get(f"/api/spaces/{space_id}").json()
    (done,) = space["imports"]
    assert (done["status"], done["documents"], done["skipped"]) == ("done", 2, [])
    assert [(d["name"], d["url"], d["status"], d["format"]) for d in space["documents"]] == [
        ("Sam Rivera", "https://sam.example", "ready", "html"),
        ("Ledger", "https://sam.example/ledger/", "ready", "html"),
    ]
    ledger = space["documents"][1]
    pages = client.get(f"/api/documents/{ledger['id']}/pages").json()
    assert [p["text"] for p in pages["pages"]] == [
        "Ledger\n\nKey decisions\n\nAn append-only event log."
    ]
    assert list(upload_dir.iterdir()) == []  # the fetched copies are gone once read


def test_importing_again_adds_only_what_is_new(client: TestClient, importer: Worker) -> None:
    space_id = personal_space(client)
    start_import(client, space_id, "website", "https://sam.example")
    run_all(importer)

    start_import(client, space_id, "website", "https://sam.example")
    run_all(importer)

    space = client.get(f"/api/spaces/{space_id}").json()
    assert len(space["documents"]) == 2
    assert (space["imports"][1]["documents"], space["imports"][1]["skipped"]) == (
        0,
        ["2 already imported"],
    )


def test_a_failed_import_says_why(client: TestClient, importer: Worker) -> None:
    space_id = personal_space(client)
    start_import(client, space_id, "website", "https://sam.example/missing")
    start_import(client, space_id, "github", "@sam")  # the fake web has no GitHub

    run_all(importer)

    space = client.get(f"/api/spaces/{space_id}").json()
    assert [(i["source"], i["status"], i["error"]) for i in space["imports"]] == [
        ("https://sam.example/missing", "failed", "sam.example/missing was not found (404)."),
        ("sam", "failed", "There is no GitHub user named sam."),
    ]
    assert space["documents"] == []


@pytest.mark.parametrize(
    ("kind", "source", "message"),
    [
        ("website", "not a site", "Enter a web address"),
        ("github", "sam/repo", "Enter a GitHub username"),
        ("rss", "sam.example", "Input should be 'website' or 'github'"),
    ],
)
def test_bad_imports_are_refused(client: TestClient, kind: str, source: str, message: str) -> None:
    response = start_import(client, personal_space(client), kind, source)

    assert response.status_code == 422
    assert message in response.json()["detail"][0]["msg"]


def test_deleting_a_space_deletes_its_imports(client: TestClient, importer: Worker) -> None:
    space_id = personal_space(client)
    start_import(client, space_id, "website", "sam.example")
    run_all(importer)

    assert client.delete(f"/api/spaces/{space_id}").status_code == 204
    assert client.get(f"/api/spaces/{space_id}").status_code == 404
