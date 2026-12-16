"""What an import produces: files to read, as if the user had uploaded them."""

import re
from dataclasses import dataclass, field

_SLASHES = re.compile(r"[\\/]+")


@dataclass(frozen=True)
class Source:
    name: str  # shown in the app and in citations, e.g. "Oracle" or "Oracle (GitHub)"
    url: str  # where it came from, linked from the app
    content: bytes  # an HTML page or a PDF, read by the same parsers as uploads


@dataclass
class Collected:
    sources: list[Source] = field(default_factory=list)
    # What was left out and why, shown to the user: "oracle: not found (404)".
    skipped: list[str] = field(default_factory=list)


def document_name(title: str) -> str:
    """A title as a document name. Names double as file names, so slashes go."""
    return _SLASHES.sub("-", " ".join(title.split()))[:200] or "page"
