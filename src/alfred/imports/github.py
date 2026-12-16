"""Reading a GitHub account: the README of each of its public repositories.

Through GitHub's REST API, which renders a README to HTML for us, so READMEs go through
the same HTML parser as any web page. Without a token GitHub allows 60 requests an hour per
address: one for the list of repositories, then one per README.
"""

import html
import re

from pydantic import BaseModel, TypeAdapter, ValidationError

from alfred.imports.fetch import Fetcher, FetchError
from alfred.imports.sources import Collected, Source, document_name

API = "https://api.github.com"
MAX_REPOS = 15

# GitHub's rules: letters, digits and single hyphens, not at either end; at most 39.
USERNAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")

_JSON = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
_RENDERED = {**_JSON, "Accept": "application/vnd.github.html+json"}


class _Repo(BaseModel):
    """The fields used from GitHub's answer, which is checked: it is outside input."""

    name: str
    full_name: str
    html_url: str
    description: str | None = None
    language: str | None = None
    topics: list[str] = []
    fork: bool = False


_REPOS = TypeAdapter(list[_Repo])


def read_github(user: str, fetcher: Fetcher, max_repos: int = MAX_REPOS) -> Collected:
    """Raises FetchError if the account can't be read; a missing README is only noted."""
    if not USERNAME.match(user):
        raise FetchError(f"{user} is not a GitHub username.")
    try:
        response = fetcher.get(
            f"{API}/users/{user}/repos?type=owner&sort=pushed&per_page=100", headers=_JSON
        )
        repos = _REPOS.validate_json(response.body)
    except FetchError as e:
        raise _explain(e, user) from e
    except ValidationError as e:
        raise FetchError("GitHub's answer could not be read.") from e

    collected = Collected()
    own = [repo for repo in repos if not repo.fork]
    if forks := len(repos) - len(own):
        collected.skipped.append(f"{forks} forked repositories left out")
    if len(own) > max_repos:
        collected.skipped.append(f"Only the {max_repos} most recently updated repositories")
    for repo in own[:max_repos]:
        try:
            readme = fetcher.get(f"{API}/repos/{repo.full_name}/readme", headers=_RENDERED)
        except FetchError as e:
            if e.status == 404:
                collected.skipped.append(f"{repo.name}: no README")
                continue
            raise _explain(e, user) from e
        collected.sources.append(
            Source(
                name=document_name(f"{repo.name} (GitHub)"),
                url=repo.html_url,
                content=_page(repo, readme.body.decode("utf-8", "replace")).encode(),
            )
        )
    return collected


def _page(repo: _Repo, readme_html: str) -> str:
    """The README as a web page, with the repository's own description at the top."""
    about = [repo.description, repo.language and f"Language: {repo.language}"]
    if repo.topics:
        about.append(f"Topics: {', '.join(repo.topics)}")
    intro = "".join(f"<p>{html.escape(line)}</p>" for line in about if line)
    title = html.escape(repo.name)
    # The README's own HTML comes from GitHub's renderer, which sanitizes it.
    return (
        f"<!DOCTYPE html><html><head><title>{title}</title></head><body><main>"
        f"<h1>{title}</h1>{intro}{readme_html}</main></body></html>"
    )


def _explain(error: FetchError, user: str) -> FetchError:
    if error.status == 404:
        return FetchError(f"There is no GitHub user named {user}.", 404)
    if error.status in (403, 429):
        return FetchError(
            "GitHub's limit for requests without an account was reached. Try again in an hour.",
            error.status,
        )
    return error
