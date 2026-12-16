"""Reading a website: its start page, and the pages and PDFs it links to on the same site.

Capped, sequential and polite: at most `max_pages` documents, one request at a time, and
pages that the site's robots.txt asks robots to leave alone are left alone.
"""

import hashlib
import posixpath
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup, Tag

from alfred.imports.fetch import USER_AGENT, Fetcher, FetchError, Response
from alfred.imports.sources import Collected, Source, document_name
from alfred.ingest.html_parser import page_title

MAX_PAGES = 20

_HTML = {"text/html", "application/xhtml+xml"}
_PDF = "application/pdf"
# Links to these are never pages: not worth a request.
_ASSETS = {
    ".avif", ".css", ".gif", ".ico", ".jpeg", ".jpg", ".js", ".json", ".mjs", ".mp3",
    ".mp4", ".png", ".svg", ".ttf", ".webm", ".webp", ".woff", ".woff2", ".xml", ".zip",
}  # fmt: skip


def read_website(start: str, fetcher: Fetcher, max_pages: int = MAX_PAGES) -> Collected:
    """Raises FetchError if the start page can't be read; other failures are only noted."""
    first = fetcher.get(start)
    if first.content_type not in _HTML:
        raise FetchError(f"{start} is not a web page.")
    site = _site(first.url)
    robots = _robots(first.url, fetcher)

    collected = Collected()
    seen_urls = {_key(start), _key(first.url)}
    seen_content: set[str] = set()
    links: list[str] = []
    attempts = 0

    def next_page() -> Response | None:
        """The oldest linked page not yet visited, so pages are read breadth first."""
        nonlocal attempts
        while links and attempts < 3 * max_pages:
            url = links.pop(0)
            if _key(url) in seen_urls or _site(url) != site or _is_asset(url):
                continue
            seen_urls.add(_key(url))
            if robots and not robots.can_fetch(USER_AGENT, url):
                collected.skipped.append(f"{_short(url)}: the site asks robots not to read it")
                continue
            attempts += 1
            try:
                response = fetcher.get(url)
            except FetchError as e:
                collected.skipped.append(str(e))
                continue
            if response.content_type in _HTML or response.content_type == _PDF:
                return response
        return None

    response: Response | None = first
    while response is not None:
        digest = hashlib.sha256(response.body).hexdigest()
        if digest not in seen_content:  # else the same page under a second address
            seen_content.add(digest)
            if len(collected.sources) == max_pages:
                collected.skipped.append(f"Stopped after {max_pages} pages.")
                break
            collected.sources.append(_source(response))
            if response.content_type in _HTML:
                links.extend(_links(response))
        response = next_page()
    return collected


def _source(response: Response) -> Source:
    if response.content_type == _PDF:
        name = posixpath.basename(urlsplit(response.url).path) or "document.pdf"
    else:
        name = page_title(response.body) or _short(response.url)
    return Source(name=document_name(name), url=response.url, content=response.body)


def _links(response: Response) -> list[str]:
    soup = BeautifulSoup(response.body, "html.parser")
    found = []
    for anchor in soup.find_all("a", href=True):
        if isinstance(anchor, Tag):
            href = str(anchor["href"]).strip()
            url = urldefrag(urljoin(response.url, href)).url
            if urlsplit(url).scheme in ("http", "https"):
                found.append(url)
    return found


def _robots(url: str, fetcher: Fetcher) -> RobotFileParser | None:
    """The site's robots.txt rules, or None when it has none we can read."""
    parts = urlsplit(url)
    try:
        response = fetcher.get(f"{parts.scheme}://{parts.netloc}/robots.txt")
    except FetchError:
        return None
    if response.content_type != "text/plain":
        return None  # some sites answer every address with their home page
    robots = RobotFileParser()
    robots.parse(response.body.decode("utf-8", "replace").splitlines())
    return robots


def _site(url: str) -> str:
    """The host, with "www." dropped: www.example.com and example.com are one site."""
    return (urlsplit(url).hostname or "").removeprefix("www.")


def _key(url: str) -> str:
    """An address without the details that don't change which page it is."""
    parts = urlsplit(urldefrag(url).url)
    path = parts.path.rstrip("/") or "/"
    return f"{_site(url)}{path}?{parts.query}"


def _is_asset(url: str) -> bool:
    return posixpath.splitext(urlsplit(url).path)[1].lower() in _ASSETS


def _short(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.hostname}{parts.path}".rstrip("/")
