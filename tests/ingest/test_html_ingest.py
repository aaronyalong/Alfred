from pathlib import Path

import pytest

from alfred.ingest import BlockKind, Limits, SourceFormat, Unit, ingest
from alfred.ingest.errors import TooManyPagesError
from alfred.ingest.html_parser import page_title

# A made-up portfolio page, shaped like real ones: site chrome around a <main>, a header
# with the page's title, panels in <dialog>s, styled <span>s, and link-only navigation.
PAGE = """<!DOCTYPE html>
<html><head><title>Ledger · Sam Rivera</title><style>main { color: red }</style></head>
<body>
  <header><nav><a href="/">Home</a> <a href="/projects">Projects</a></nav></header>
  <dialog id="search">Search the site</dialog>
  <main>
    <a href="/projects">← All projects</a>
    <header>
      <h1>Ledger</h1>
      <p>An expense tracker that
         reconciles bank exports.</p>
    </header>
    <h2>Key decisions</h2>
    <h3>An append-only event log</h3>
    <p>Every change is an event, so a balance can be <em>replayed</em> from the start.<br>
       Undo is a new event.</p>
    <p class="stat"><span>99.9%</span><span>of imports reconciled</span></p>
    <ul><li>Python<ul><li>FastAPI</li></ul></li><li>Postgres</li></ul>
    <p>Read the <a href="/log">dev log</a> for details.</p>
    <div hidden>Draft notes</div>
    <div aria-hidden="true">decorative</div>
    <script>track()</script>
    <dialog id="roles"><h2>Experience</h2><p>Backend engineer at Northwind.</p></dialog>
    <h2>Results</h2>
    <table><tr><th>Setup</th><th>Time</th></tr><tr><td>Batch</td><td>4 s</td></tr></table>
    <pre>def replay(events):
    return sum(events)</pre>
    <ul><li><a href="https://example.com/repo">Repository</a></li></ul>
  </main>
  <footer>© 2026 Sam Rivera</footer>
</body></html>
"""


def write(tmp_path: Path, html: str, name: str = "ledger.html") -> Path:
    path = tmp_path / name
    path.write_text(html, encoding="utf-8")
    return path


def texts(path: Path) -> list[list[str]]:
    return [[block.text for block in page.blocks] for page in ingest(path).pages]


def test_reads_the_main_content_split_into_sections_at_headings(tmp_path: Path) -> None:
    parsed = ingest(write(tmp_path, PAGE))

    assert (parsed.format, parsed.unit) == (SourceFormat.HTML, Unit.SECTION)
    assert parsed.parser.startswith("beautifulsoup4-")
    assert [[b.text for b in page.blocks] for page in parsed.pages] == [
        ["Ledger", "An expense tracker that reconciles bank exports."],
        # A heading followed directly by a subheading stays with it.
        [
            "Key decisions",
            "An append-only event log",
            "Every change is an event, so a balance can be replayed from the start.\n"
            "Undo is a new event.",
            "99.9% of imports reconciled",
            "- Python",
            "  - FastAPI",
            "- Postgres",
            "Read the dev log for details.",
        ],
        ["Experience", "Backend engineer at Northwind."],  # a panel inside <main>
        [
            "Results",
            "Setup | Time\nBatch | 4 s",
            "def replay(events):\n    return sum(events)",
        ],
    ]
    assert parsed.page(1).blocks[0].kind is BlockKind.TITLE
    assert parsed.page(4).blocks[1].kind is BlockKind.TABLE


def test_without_main_the_site_chrome_is_left_out(tmp_path: Path) -> None:
    html = PAGE.replace("<main>", "<div>").replace("</main>", "</div>")

    everything = "\n".join(text for page in texts(write(tmp_path, html)) for text in page)

    assert "Every change is an event" in everything
    for chrome in ("Home", "Search the site", "© 2026", "Backend engineer"):
        assert chrome not in everything  # nav, dialogs and the footer


def test_page_title_prefers_the_first_heading() -> None:
    assert page_title(PAGE.encode()) == "Ledger"
    assert page_title(b"<html><title> Notes  page </title><body></body></html>") == "Notes page"
    assert page_title(b"<html><body><p>No title</p></body></html>") is None


def test_rejects_pages_with_too_many_sections(tmp_path: Path) -> None:
    sections = "".join(f"<h2>Part {n}</h2><p>Text of part {n}.</p>" for n in range(3))
    path = write(tmp_path, f"<!doctype html><html><body><main>{sections}</main></body></html>")

    with pytest.raises(TooManyPagesError):
        ingest(path, Limits(max_pages=2))
