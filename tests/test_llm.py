from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import anthropic

# The SDK's errors are built on its own copy of httpx, so the fakes are too.
import httpx2
import pytest
from anthropic.types.beta import BetaMessage
from pydantic import BaseModel

from alfred import llm
from alfred.config import get_settings
from alfred.llm import DiskCache, LLMError, Usage, final_text, make_client, request_key


def message(model: str = "claude-opus-5-5", **tokens: int) -> BetaMessage:
    usage = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_creation_input_tokens": None,
        "cache_read_input_tokens": None,
        **tokens,
    }
    return cast(BetaMessage, SimpleNamespace(model=model, usage=SimpleNamespace(**usage)))


def test_usage_prices_every_kind_of_token() -> None:
    usage = Usage()

    usage.add(
        message(
            input_tokens=1_000,
            output_tokens=200,
            cache_creation_input_tokens=10_000,
            cache_read_input_tokens=20_000,
        )
    )

    expected = (1_000 * 4.00 + 200 * 20.00 + 10_000 * 5.00 + 20_000 * 0.20) / 1e6
    assert usage.cost_usd == pytest.approx(expected)
    assert (usage.calls, usage.cache_write_tokens, usage.cache_read_tokens) == (1, 10_000, 20_000)


def test_cost_is_unknown_once_a_call_ran_on_an_unpriced_model() -> None:
    usage = Usage()

    usage.add(message(input_tokens=1_000))
    usage.add(message("some-fallback-model", input_tokens=1_000))

    assert usage.cost_usd is None
    assert usage.served_by == {"claude-opus-5-5", "some-fallback-model"}


def test_final_text_is_the_last_text_block() -> None:
    blocks: list[Any] = [
        SimpleNamespace(type="text", text="partial answer from the declined model"),
        SimpleNamespace(type="fallback"),
        SimpleNamespace(type="text", text="the answer"),
    ]

    assert final_text(cast(BetaMessage, SimpleNamespace(content=blocks))) == "the answer"


class Answer(BaseModel):
    value: int


def test_disk_cache_round_trips_and_misses_on_bad_files(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    key = request_key(model="m", prompt="p")

    assert cache.get(key, Answer) is None
    cache.put(key, Answer(value=3))
    assert cache.get(key, Answer) == Answer(value=3)
    (tmp_path / "cache" / f"{key}.json").write_text("{broken", encoding="utf-8")
    assert cache.get(key, Answer) is None


def test_request_keys_change_with_any_part_of_the_request() -> None:
    assert request_key(model="a", prompt="p") == request_key(prompt="p", model="a")
    assert request_key(model="a", prompt="p") != request_key(model="b", prompt="p")


@pytest.fixture
def no_credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """No key in the environment, no .env file and no credentials saved in the home folder."""
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()  # later tests read the real settings again


@pytest.mark.usefixtures("no_credentials")
def test_a_client_without_credentials_is_refused_with_a_hint() -> None:
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        make_client()


@pytest.mark.usefixtures("no_credentials")
def test_a_client_uses_the_key_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-123")
    get_settings.cache_clear()

    assert make_client().api_key == "test-key-123"


def _api_error(kind: type[anthropic.APIStatusError], status: int, message: str) -> Any:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": message}}
    response = httpx2.Response(status, request=request, json=body)
    return kind(f"Error code: {status} - {body}", response=response, body=body)


CREDIT = (
    "Your credit balance is too low to access the Anthropic API. "
    "Please go to Plans & Billing to upgrade or purchase credits."
)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            _api_error(anthropic.BadRequestError, 400, CREDIT),
            "The Anthropic account is out of credit. Add credit at console.anthropic.com "
            "(Plans & Billing), then try again.",
        ),
        (
            _api_error(anthropic.AuthenticationError, 401, "invalid x-api-key"),
            f"Claude didn't accept the API key. {llm.KEY_HINT}, and it must be a valid key.",
        ),
        (
            _api_error(anthropic.RateLimitError, 429, "rate limited"),
            "Claude is getting too many requests right now. Try again in a minute.",
        ),
        (
            _api_error(anthropic.InternalServerError, 529, "Overloaded"),
            "Claude is overloaded or down right now. Try again in a few minutes.",
        ),
        (
            anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.example")),
            "Couldn't reach Claude. Check the internet connection, then try again.",
        ),
        (
            anthropic.APITimeoutError(request=httpx2.Request("POST", "https://api.example")),
            "Claude took too long to write questions. Try again.",
        ),
        # Anything else: the API's own words, without the status code and JSON around them.
        (
            _api_error(anthropic.BadRequestError, 400, "max_tokens: too large"),
            "Couldn't write questions: max_tokens: too large",
        ),
    ],
)
def test_api_errors_are_explained_plainly(error: anthropic.APIError, expected: str) -> None:
    assert llm.explain(error, "write questions") == expected
