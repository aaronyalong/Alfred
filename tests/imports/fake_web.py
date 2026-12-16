"""A fake web for import tests: made-up hosts, a fake DNS, and canned answers."""

import json
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from alfred.imports.fetch import Fetcher, FetchError

PUBLIC = "93.184.216.34"
# The DNS: every made-up host is public, except the ones that pose as internal services.
ADDRESSES = {"internal.example": ["10.0.0.5"], "sneaky.example": [PUBLIC, "127.0.0.1"]}

Answer = httpx.Response | Callable[[httpx.Request], httpx.Response]


def resolve(host: str) -> list[str]:
    if host == "nowhere.example":
        raise FetchError(f"Couldn't find {host}.")
    return ADDRESSES.get(host, [PUBLIC])


def html(body: str, title: str = "") -> httpx.Response:
    page = f"<!DOCTYPE html><html><head><title>{title}</title></head><body>{body}</body></html>"
    return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=page)


def as_json(data: Any, status: int = 200) -> httpx.Response:
    return httpx.Response(
        status, headers={"content-type": "application/json"}, text=json.dumps(data)
    )


def redirect(to: str) -> httpx.Response:
    return httpx.Response(302, headers={"location": to})


class FakeWeb:
    """Answers by full URL; anything else is a 404. Records every request it gets."""

    def __init__(self, answers: Mapping[str, Answer]) -> None:
        self.answers = dict(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.answers.get(str(request.url))
        if answer is None:
            return httpx.Response(404, text="not found")
        return answer(request) if callable(answer) else answer

    def fetcher(self, **limits: Any) -> Fetcher:
        client = httpx.Client(transport=httpx.MockTransport(self))
        return Fetcher(client, resolve, **limits)

    @property
    def urls(self) -> list[str]:
        return [str(r.url) for r in self.requests]
