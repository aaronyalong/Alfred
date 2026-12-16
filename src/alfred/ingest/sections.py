"""Splitting a document with no fixed pages (DOCX, HTML) into citable sections.

A new section starts at every heading, and also whenever a section would grow past about
one printed page. Many real documents use no heading styles at all (headings are just bold
or plain text), so without the size cap the whole file would become one section, and every
citation would read "section 1".
"""

from dataclasses import dataclass

from alfred.ingest.models import Block, BlockKind

# About one printed page. Sections are only ever split between pieces, so a single longer
# paragraph or table stays whole (quotes used in citations must not be cut).
MAX_SECTION_CHARS = 3000


@dataclass(frozen=True)
class Piece:
    """One paragraph or table, with what it contains that can't be extracted."""

    block: Block | None
    visuals: int = 0
    equations: int = 0

    @property
    def size(self) -> int:
        return len(self.block.text) if self.block else 0


def split_into_sections(pieces: list[Piece]) -> list[list[Piece]]:
    sections: list[list[Piece]] = []
    current: list[Piece] = []
    for piece in pieces:
        is_heading = piece.block is not None and piece.block.kind is BlockKind.TITLE
        too_long = sum(p.size for p in current) + piece.size > MAX_SECTION_CHARS
        if current and is_heading and not _only_headings(current):
            sections.append(current)
            current = []
        elif current and too_long:
            # "Keep with next": a heading-like last line moves along with its content.
            carried = (
                [current.pop()] if len(current) > 1 and _looks_like_heading(current[-1]) else []
            )
            sections.append(current)
            current = carried
        current.append(piece)
    if current:
        sections.append(current)
    return sections


def _only_headings(pieces: list[Piece]) -> bool:
    """A heading followed directly by a subheading belongs with it ("Oracle" > "Problem")."""
    return all(p.block is None or p.block.kind is BlockKind.TITLE for p in pieces)


def _looks_like_heading(piece: Piece) -> bool:
    """A short, unstyled line such as "Part III: Application Problems (30%)"."""
    if piece.block is None or piece.block.kind is not BlockKind.TEXT:
        return False
    text = piece.block.text
    return len(text) < 80 and not text.lstrip().startswith("- ") and not text.endswith(".")
