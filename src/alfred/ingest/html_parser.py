"""Baseline HTML parser: a web page's main content, in reading order, via BeautifulSoup.

A web page has no pages to cite, so like a DOCX file it is split into sections at its
headings (see sections.py). Only the page's own content is read: when it marks it with
<main> or <article>, only that, and never menus, scripts, forms or hidden elements.

Text is read the way a browser shows it: runs of whitespace (line breaks in the HTML source
included) become one space, and only <br> breaks a line. Text that is nothing but links
("← All projects", a row of social links) is navigation, not content, and is left out.
"""

import re
from importlib.metadata import version
from pathlib import Path

from bs4 import BeautifulSoup, Tag
from bs4.element import CData, Comment, Declaration, Doctype, NavigableString, ProcessingInstruction

from alfred.ingest.errors import IngestError, TooManyPagesError
from alfred.ingest.models import Block, BlockKind, Page
from alfred.ingest.sections import Piece, split_into_sections
from alfred.ingest.text import clean_text

PARSER_NAME = f"beautifulsoup4-{version('beautifulsoup4')}"

_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# Never content: code, styling, controls, and things shown only on demand.
_SKIP = {
    "script", "style", "noscript", "template", "svg", "canvas", "iframe", "object", "nav",
    "form", "button", "select", "textarea", "input", "head",
}  # fmt: skip
# Site-wide chrome. Skipped only when the page has no <main> or <article>: inside one, a
# <header> holds the page's own title and introduction, and a <dialog> a panel of content
# that opens on a click (outside one, it is a cookie banner or a search box).
_CHROME = {"header", "footer", "aside", "dialog"}
# Inline elements that sites style as separate lines ("0.90" above "top-3 score"), so
# their text is kept apart. A space too many is harmless; words run together are not.
_SEPARATE = {"span", "label", "time", "data", "output"}
_WHITESPACE = re.compile(r"\s+")
_LISTS = {"ul", "ol"}
# Elements that start a new block of text. Anything else (a, span, em, code, ...) is inline.
_BLOCKS = {
    "address", "article", "blockquote", "dd", "details", "div", "dl", "dt", "figcaption",
    "figure", "hr", "li", "main", "p", "section", "summary", "aside", "header", "footer",
    *_HEADINGS, *_LISTS,
}  # fmt: skip
_NOT_TEXT = (Comment, Declaration, Doctype, ProcessingInstruction, CData)


def parse_html(path: Path, max_pages: int) -> tuple[Page, ...]:
    try:
        soup = BeautifulSoup(path.read_bytes(), "html.parser")
    except Exception as e:  # untrusted input: any failure to parse becomes a user-facing error
        raise IngestError(f"Could not read {path.name}: {e}") from e

    content = soup.find("main") or soup.find("article")
    root = content or soup.body or soup
    reader = _Reader(skip_chrome=content is None)
    reader.read(root)
    sections = split_into_sections(reader.pieces)
    if len(sections) > max_pages:
        raise TooManyPagesError(
            f"{path.name} splits into {len(sections)} sections; the limit is {max_pages}"
        )
    return tuple(
        Page(number=n, blocks=tuple(p.block for p in section if p.block))
        for n, section in enumerate(sections, start=1)
    )


def page_title(html: bytes) -> str | None:
    """The page's own title: its first <h1>, else its <title>. Used to name a fetched page."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in (soup.find("h1"), soup.title):
        if isinstance(tag, Tag) and (text := " ".join(tag.get_text(" ").split())):
            return text
    return None


class _Reader:
    """Walks the tree, collecting text into blocks: headings, paragraphs, list items, tables."""

    def __init__(self, *, skip_chrome: bool) -> None:
        self.pieces: list[Piece] = []
        self._skip = _SKIP | _CHROME if skip_chrome else _SKIP
        self._words: list[str] = []
        self._has_plain_text = False  # whether the words include any outside a link
        self._link_depth = 0
        self._list_depth = 0
        self._bullet = ""  # the list marker for the text being collected

    def read(self, node: Tag) -> None:
        for child in node.children:
            if isinstance(child, NavigableString):
                if not isinstance(child, _NOT_TEXT):
                    text = _WHITESPACE.sub(" ", str(child))
                    self._words.append(text)
                    if text.strip() and not self._link_depth:
                        self._has_plain_text = True
            elif isinstance(child, Tag) and not self._hidden(child):
                self._element(child)

    def _element(self, tag: Tag) -> None:
        name = tag.name
        if name in _HEADINGS:
            self._flush()
            self._add(BlockKind.TITLE, " ".join(tag.get_text(" ").split()))
        elif name == "table":
            self._flush()
            self._add(BlockKind.TABLE, _table_text(tag))
        elif name == "pre":  # code: keep its line breaks and indentation
            self._flush()
            self._add(BlockKind.TEXT, tag.get_text())
        elif name == "br":
            self._words.append("\n")
        elif name in _LISTS:
            self._flush()
            self._list_depth += 1
            self.read(tag)
            self._flush()
            self._list_depth -= 1
        elif name == "li":
            self._flush()
            self._bullet = "  " * max(self._list_depth - 1, 0) + "- "
            self.read(tag)
            self._flush()
        elif name in _BLOCKS:
            self._flush()
            self.read(tag)
            self._flush()
        elif name == "a":
            self._link_depth += 1
            self.read(tag)
            self._link_depth -= 1
        elif name in _SEPARATE:
            self._words.append(" ")
            self.read(tag)
            self._words.append(" ")
        else:
            self.read(tag)

    def _hidden(self, tag: Tag) -> bool:
        return tag.name in self._skip or tag.has_attr("hidden") or tag.get("aria-hidden") == "true"

    def _flush(self) -> None:
        # Inline whitespace collapses as a browser would, keeping <br> line breaks.
        lines = (" ".join(line.split()) for line in "".join(self._words).split("\n"))
        text = "\n".join(line for line in lines if line)
        if text and self._has_plain_text:
            self._add(BlockKind.TEXT, text, prefix=self._bullet)
        self._words.clear()
        self._has_plain_text = False
        self._bullet = ""

    def _add(self, kind: BlockKind, text: str, prefix: str = "") -> None:
        if text := clean_text(text):  # strips leading spaces, so the indent is added after
            self.pieces.append(Piece(block=Block(kind=kind, text=prefix + text)))


def _table_text(table: Tag) -> str:
    rows = []
    for row in table.find_all("tr"):
        cells = [" ".join(c.get_text(" ").split()) for c in row.find_all(["th", "td"])]
        rows.append(" | ".join(cells))
    return "\n".join(rows)
