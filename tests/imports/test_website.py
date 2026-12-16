import httpx
import pytest

from alfred.imports import FetchError, read_website, website_url
from tests.imports.fake_web import FakeWeb, html, redirect

PDF = httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF-1.7 resume")
ROBOTS = httpx.Response(
    200, headers={"content-type": "text/plain"}, text="User-agent: *\nDisallow: /private/\n"
)

HOME = """
<nav><a href="/">Home</a> <a href="/projects/ledger/">Ledger</a> <a href="#top">Top</a></nav>
<main>
  <h1>Sam Rivera</h1>
  <a href="/projects/ledger">Ledger again</a>
  <a href="/projects/kiln/">Kiln</a>
  <a href="/Sam-Rivera-Resume.pdf">Resume</a>
  <a href="/private/drafts/">Drafts</a>
  <a href="/projects/gone/">Gone</a>
  <a href="/logo.png">Logo</a>
  <a href="https://elsewhere.example/">A friend's site</a>
  <a href="mailto:sam@sam.example">Email</a>
</main>
"""


def test_reads_the_site_and_the_pages_and_pdfs_it_links_to() -> None:
    web = FakeWeb(
        {
            "https://sam.example/": redirect("https://www.sam.example/"),
            "https://www.sam.example/": html(HOME, title="Sam Rivera"),
            "https://www.sam.example/robots.txt": ROBOTS,
            "https://www.sam.example/projects/ledger/": html("<h1>Ledger</h1><p>Ledgers.</p>"),
            "https://www.sam.example/projects/kiln/": html("<h1>Kiln / v2</h1><p>Kilns.</p>"),
            "https://www.sam.example/Sam-Rivera-Resume.pdf": PDF,
        }
    )

    collected = read_website("https://sam.example/", web.fetcher())

    assert [(s.name, s.url) for s in collected.sources] == [
        ("Sam Rivera", "https://www.sam.example/"),
        ("Ledger", "https://www.sam.example/projects/ledger/"),
        ("Kiln - v2", "https://www.sam.example/projects/kiln/"),  # a name is also a file name
        ("Sam-Rivera-Resume.pdf", "https://www.sam.example/Sam-Rivera-Resume.pdf"),
    ]
    assert collected.sources[-1].content == b"%PDF-1.7 resume"
    assert collected.skipped == [
        "www.sam.example/private/drafts: the site asks robots not to read it",
        "www.sam.example/projects/gone was not found (404).",
    ]
    # Each page once (not again for "/projects/ledger" without the slash), no other sites,
    # no images, no mail links.
    fetched = web.urls
    assert fetched.count("https://www.sam.example/projects/ledger/") == 1
    assert not any(u.endswith(("/projects/ledger", "logo.png")) for u in fetched)
    assert not any("elsewhere" in u or "private" in u for u in fetched)


def test_stops_at_the_page_limit_and_skips_copies() -> None:
    links = "".join(f'<a href="/p{n}">{n}</a>' for n in range(5))
    answers = {f"https://sam.example/p{n}": html(f"<h1>Page {n}</h1>") for n in range(5)}
    answers["https://sam.example/p1"] = html("<h1>Page 0</h1>")  # the same page as /p0
    web = FakeWeb({"https://sam.example/": html(links, title="Home"), **answers})

    collected = read_website("https://sam.example/", web.fetcher(), max_pages=3)

    assert [s.name for s in collected.sources] == ["Home", "Page 0", "Page 2"]
    assert collected.skipped == ["Stopped after 3 pages."]


def test_the_start_page_must_be_a_web_page() -> None:
    web = FakeWeb({"https://sam.example/cv.pdf": PDF})

    with pytest.raises(FetchError, match="not a web page"):
        read_website("https://sam.example/cv.pdf", web.fetcher())
    with pytest.raises(FetchError, match="not found"):
        read_website("https://sam.example/nothing", web.fetcher())


@pytest.mark.parametrize(
    ("typed", "url"),
    [
        ("sam.example", "https://sam.example"),
        ("  http://sam.example/work ", "http://sam.example/work"),
        ("https://www.sam.example/", "https://www.sam.example/"),
    ],
)
def test_web_addresses_are_completed(typed: str, url: str) -> None:
    assert website_url(typed) == url


@pytest.mark.parametrize("typed", ["", "sam", "ftp://sam.example", "javascript:alert(1)"])
def test_bad_web_addresses_are_refused(typed: str) -> None:
    with pytest.raises(ValueError, match="web address"):
        website_url(typed)
