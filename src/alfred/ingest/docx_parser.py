"""Baseline DOCX parser: paragraphs, lists and tables in document order, via python-docx.

A DOCX file has no fixed pages: where page breaks fall depends on the viewer. So the
document is split into sections instead (see sections.py).
"""

import re
from importlib.metadata import version
from pathlib import Path

from docx import Document as open_docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from alfred.ingest.errors import IngestError, TooManyPagesError
from alfred.ingest.issues import MATH_NS, equation_issue, visual_issue
from alfred.ingest.models import Block, BlockKind, Page
from alfred.ingest.sections import Piece, split_into_sections
from alfred.ingest.text import clean_text

PARSER_NAME = f"python-docx-{version('python-docx')}"

_TRAILING_NUMBER = re.compile(r"(\d+)$")


def parse_docx(path: Path, max_pages: int) -> tuple[Page, ...]:
    try:
        document = open_docx(str(path))
    except Exception as e:  # untrusted input: any failure to parse becomes a user-facing error
        raise IngestError(f"Could not open {path.name}: {e}") from e

    pieces = [_to_piece(item) for item in document.iter_inner_content()]
    sections = split_into_sections(pieces)
    if len(sections) > max_pages:
        raise TooManyPagesError(
            f"{path.name} splits into {len(sections)} sections; the limit is {max_pages}"
        )
    return tuple(_to_page(n, section) for n, section in enumerate(sections, start=1))


def _to_page(number: int, section: list[Piece]) -> Page:
    issues: list[str] = []
    if visuals := sum(p.visuals for p in section):
        issues.append(visual_issue(visuals))
    if equations := sum(p.equations for p in section):
        issues.append(equation_issue(equations))
    blocks = tuple(p.block for p in section if p.block)
    return Page(number=number, blocks=blocks, issues=tuple(issues))


def _to_piece(item: Paragraph | Table) -> Piece:
    element = item._element  # the underlying XML, for what python-docx has no API for
    visuals = sum(1 for _ in element.iter(qn("w:drawing"), qn("w:pict")))
    equations = len(element.findall(f".//{{{MATH_NS}}}oMath"))
    block = _table_block(item) if isinstance(item, Table) else _paragraph_block(item)
    return Piece(block=block, visuals=visuals, equations=equations)


def _paragraph_block(paragraph: Paragraph) -> Block | None:
    text = clean_text(paragraph.text)
    if not text:
        return None
    if _is_heading(paragraph):
        return Block(kind=BlockKind.TITLE, text=text)
    level = _list_level(paragraph)
    if level is not None:
        text = "  " * level + "- " + text
    return Block(kind=BlockKind.TEXT, text=text)


def _table_block(table: Table) -> Block | None:
    rows: list[str] = []
    for row in table.rows:
        cells = []
        previous = None
        for cell in row.cells:
            if previous is not None and cell._tc is previous._tc:
                continue  # a merged cell is returned once per grid column it spans
            cells.append(" ".join(cell.text.split()))
            previous = cell
        rows.append(" | ".join(cells))
    text = clean_text("\n".join(rows))
    return Block(kind=BlockKind.TABLE, text=text) if text else None


def _style_name(paragraph: Paragraph) -> str:
    return (paragraph.style.name if paragraph.style else None) or ""


def _is_heading(paragraph: Paragraph) -> bool:
    # Built-in style names; documents created in a localized Word may use other names.
    name = _style_name(paragraph)
    return name == "Title" or name.startswith("Heading")


def _list_level(paragraph: Paragraph) -> int | None:
    """Nesting level of a list item (0 = top level), or None if it isn't one."""
    if paragraph._p.xpath("./w:pPr/w:numPr"):  # numbering set on the paragraph itself
        levels = paragraph._p.xpath("./w:pPr/w:numPr/w:ilvl/@w:val")
        return int(levels[0]) if levels else 0
    name = _style_name(paragraph)
    if name.startswith("List"):  # numbering inherited from a style like "List Bullet 2"
        match = _TRAILING_NUMBER.search(name)
        return int(match.group(1)) - 1 if match else 0
    return None
