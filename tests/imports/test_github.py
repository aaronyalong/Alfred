from typing import Any

import httpx
import pytest

from alfred.imports import FetchError, github_user, read_github
from tests.imports.fake_web import FakeWeb, as_json

REPOS = "https://api.github.com/users/sam/repos?type=owner&sort=pushed&per_page=100"


def repo(name: str, **fields: Any) -> dict[str, Any]:
    return {
        "name": name,
        "full_name": f"sam/{name}",
        "html_url": f"https://github.com/sam/{name}",
        **fields,
    }


def readme(text: str) -> httpx.Response:
    return httpx.Response(200, headers={"content-type": "text/html"}, text=text)


def test_reads_the_readme_of_each_own_repository() -> None:
    web = FakeWeb(
        {
            REPOS: as_json(
                [
                    repo("ledger", description="Books <b>balanced</b>", language="Python"),
                    repo("forked-lib", fork=True),
                    repo("empty"),
                ]
            ),
            "https://api.github.com/repos/sam/ledger/readme": readme(
                "<article><h2>Why events</h2><p>Replays.</p></article>"
            ),
        }
    )

    collected = read_github("sam", web.fetcher())

    (ledger,) = collected.sources
    assert (ledger.name, ledger.url) == ("ledger (GitHub)", "https://github.com/sam/ledger")
    page = ledger.content.decode()
    assert "<p>Books &lt;b&gt;balanced&lt;/b&gt;</p>" in page  # GitHub's text is escaped
    assert "<p>Language: Python</p>" in page
    assert "<h2>Why events</h2>" in page
    assert collected.skipped == ["1 forked repositories left out", "empty: no README"]
    assert web.requests[1].headers["accept"] == "application/vnd.github.html+json"


def test_keeps_the_most_recently_updated_repositories() -> None:
    names = [f"r{n}" for n in range(4)]
    answers = {f"https://api.github.com/repos/sam/{n}/readme": readme("<p>Hi</p>") for n in names}
    web = FakeWeb({REPOS: as_json([repo(n) for n in names]), **answers})

    collected = read_github("sam", web.fetcher(), max_repos=2)

    assert [s.name for s in collected.sources] == ["r0 (GitHub)", "r1 (GitHub)"]
    assert "Only the 2 most recently updated repositories" in collected.skipped


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (httpx.Response(404), "no GitHub user named sam"),
        (httpx.Response(403), "Try again in an hour"),
        (as_json({"message": "unexpected"}), "could not be read"),
    ],
)
def test_account_errors_are_explained(answer: httpx.Response, message: str) -> None:
    web = FakeWeb({REPOS: answer})

    with pytest.raises(FetchError, match=message):
        read_github("sam", web.fetcher())


@pytest.mark.parametrize(
    "typed",
    ["sam", "@sam", " https://github.com/sam ", "github.com/sam/", "https://www.github.com/sam"],
)
def test_usernames_are_read_from_what_people_type(typed: str) -> None:
    assert github_user(typed) == "sam"


@pytest.mark.parametrize("typed", ["", "-sam", "sam--x", "sam/repo", "a" * 40, "../etc"])
def test_bad_usernames_are_refused(typed: str) -> None:
    with pytest.raises(ValueError, match="GitHub username"):
        github_user(typed)
