"""Importing a person's own material from the web: a website, a GitHub account.

What is found becomes ordinary documents, read by the same parsers as uploads.
"""

import re
from urllib.parse import urlsplit

from alfred.imports.fetch import Fetcher, FetchError
from alfred.imports.github import USERNAME, read_github
from alfred.imports.sources import Collected, Source
from alfred.imports.website import read_website

__all__ = [
    "Collected",
    "FetchError",
    "Fetcher",
    "Source",
    "github_user",
    "read_github",
    "read_website",
    "website_url",
]

_GITHUB_PROFILE = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([^/?#]+)/?$", re.IGNORECASE)


def website_url(text: str) -> str:
    """A web address as people type it ("example.com"), made complete."""
    text = text.strip()
    if "://" not in text:
        text = f"https://{text}"
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https") or "." not in (parts.hostname or ""):
        raise ValueError("Enter a web address, like example.com.")
    return text


def github_user(text: str) -> str:
    """A GitHub username, also from "@name" or a profile link."""
    text = text.strip().removeprefix("@")
    if match := _GITHUB_PROFILE.match(text):
        text = match.group(1)
    if not USERNAME.match(text):
        raise ValueError("Enter a GitHub username, like octocat.")
    return text
