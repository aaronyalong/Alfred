import httpx
import pytest

from alfred.imports.fetch import USER_AGENT, FetchError
from tests.imports.fake_web import FakeWeb, html, redirect


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",  # the cloud metadata service
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",  # IPv4 in IPv6 clothing
        "http://internal.example/",  # a name that resolves to a private address
        "http://sneaky.example/",  # one public address and one private
        "http://sam.example:8080/",  # an unusual port
        "file:///etc/passwd",
        "ftp://files.example/notes",
    ],
)
def test_refuses_anything_but_public_web_addresses(url: str) -> None:
    web = FakeWeb({})

    with pytest.raises(FetchError):
        web.fetcher().get(url)
    assert web.requests == []  # refused before any request was made


def test_follows_redirects_checking_each_one() -> None:
    web = FakeWeb(
        {
            "http://sam.example/": redirect("https://www.sam.example/home"),
            "https://www.sam.example/home": html("<p>Hi</p>"),
            "https://trap.example/": redirect("http://169.254.169.254/latest/"),
        }
    )
    fetcher = web.fetcher()

    response = fetcher.get("http://sam.example/")
    assert (response.url, response.content_type) == ("https://www.sam.example/home", "text/html")
    assert web.requests[0].headers["user-agent"] == USER_AGENT

    with pytest.raises(FetchError, match="not a public address"):
        fetcher.get("https://trap.example/")
    assert "169.254.169.254" not in " ".join(web.urls)


def test_gives_up_on_endless_redirects() -> None:
    web = FakeWeb({"https://loop.example/": redirect("https://loop.example/")})

    with pytest.raises(FetchError, match="redirects too many times"):
        web.fetcher(max_redirects=3).get("https://loop.example/")
    assert len(web.requests) == 4


def test_stops_reading_past_the_size_limit() -> None:
    def streamed(request: httpx.Request) -> httpx.Response:
        # No Content-Length: the size is only known by reading.
        return httpx.Response(200, content=iter([b"x" * 600, b"x" * 600]))

    web = FakeWeb(
        {
            "https://big.example/declared": httpx.Response(200, content=b"x" * 2000),
            "https://big.example/streamed": streamed,
        }
    )
    fetcher = web.fetcher(max_bytes=1000)

    for path in ("declared", "streamed"):
        with pytest.raises(FetchError, match="larger than"):
            fetcher.get(f"https://big.example/{path}")


def test_errors_are_explained() -> None:
    def times_out(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    web = FakeWeb({"https://slow.example/": times_out})
    fetcher = web.fetcher()

    with pytest.raises(FetchError, match=r"sam.example/missing was not found \(404\)") as error:
        fetcher.get("https://sam.example/missing")
    assert error.value.status == 404
    with pytest.raises(FetchError, match="took too long"):
        fetcher.get("https://slow.example/")
    with pytest.raises(FetchError, match=r"Couldn't find nowhere\.example"):
        fetcher.get("https://nowhere.example/")
