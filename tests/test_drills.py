from pathlib import Path

import pytest

from alfred.drills import BankError, load_topic, load_tracks, read_notes
from alfred.ingest import BlockKind, SourceFormat, Unit

NOTES = """\
# Caching

## Cache-aside

The application reads the cache first and, on a miss, loads from the database.
It then writes the value to the cache.

A second paragraph about expiry.

## Write-through

Every write goes to the cache and the database together.
"""

BANK = """\
[[questions]]
id = "miss"
section = 1
bloom = "remember"
question = "What happens on a cache miss in cache-aside?"
options = ["It loads from the database", "It returns an error", "It waits", "It retries"]
answer = 0
explanation = "On a miss the application loads the value from the database."
quote = "on a miss, loads from the database"

[[questions]]
id = "writes"
section = 2
bloom = "remember"
question = "Write-through writes to the cache only."
answer = false
explanation = "It writes to both."
quote = "goes to the cache and the database together"
"""


def write_topic(folder: Path, notes: str = NOTES, bank: str = BANK) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "caching.md").write_text(notes)
    (folder / "caching.toml").write_text(bank)
    return folder


def test_every_built_in_track_loads_and_passes_the_checks() -> None:
    tracks = load_tracks()

    assert tracks, "no built-in tracks"
    for track in tracks:
        assert track.topics
        for topic in track.topics:
            assert topic.questions, f"{track.slug}/{topic.slug} has no questions"


def test_the_right_answer_is_not_given_away_by_being_the_longest_option() -> None:
    """With four options the longest is right a quarter of the time by chance. Hand-written
    banks drift toward long, careful right answers; a third is the limit."""
    for track in load_tracks():
        choices = [q for t in track.topics for _, q in t.questions if q.type == "multiple_choice"]
        tells = [
            q
            for q in choices
            if max(map(len, q.options)) == len(q.options[q.answer])
            and sum(len(o) == len(q.options[q.answer]) for o in q.options) == 1
        ]
        assert len(tells) <= len(choices) / 3, [q.question for q in tells]


def test_notes_become_a_document_with_a_section_per_heading(tmp_path: Path) -> None:
    topic = load_topic(write_topic(tmp_path), "caching")
    document = topic.document

    assert (document.source_name, document.format, document.unit) == (
        "Caching",
        SourceFormat.MARKDOWN,
        Unit.SECTION,
    )
    first = document.pages[0]
    assert [b.kind for b in first.blocks] == [BlockKind.TITLE, BlockKind.TEXT, BlockKind.TEXT]
    assert first.blocks[1].text.endswith("It then writes the value to the cache.")
    # Each section is a topic, which the bank's questions are tagged with.
    assert [(t.id, t.pages) for t in topic.topics.topics] == [
        ("cache-aside", (1,)),
        ("write-through", (2,)),
    ]
    assert [(qid, q.topic_ids) for qid, q in topic.questions] == [
        ("miss", ("cache-aside",)),
        ("writes", ("write-through",)),
    ]


def test_ids_are_unique_within_a_bank(tmp_path: Path) -> None:
    """Ids keep a question's scores when the bank is loaded again, so they can't repeat."""
    write_topic(tmp_path, bank=BANK.replace('id = "miss"', 'id = "writes"'))

    with pytest.raises(BankError) as raised:
        load_topic(tmp_path, "caching")

    assert "id writes is used twice" in str(raised.value)


def test_a_misquoted_question_is_rejected(tmp_path: Path) -> None:
    write_topic(tmp_path, bank=BANK.replace("together", "at once"))

    with pytest.raises(BankError, match=r"caching.toml writes: quote not found on section 2"):
        load_topic(tmp_path, "caching")


@pytest.mark.parametrize(
    ("notes", "problem"),
    [
        ("## No title\n\nText.\n", "the first line must be the title"),
        ("# Title\n\nText before any section.\n", "text before the first"),
        ("# Title\n", "no '## ' sections"),
    ],
)
def test_notes_need_a_title_then_sections(tmp_path: Path, notes: str, problem: str) -> None:
    (tmp_path / "x.md").write_text(notes)

    with pytest.raises(BankError, match=problem):
        read_notes(tmp_path / "x.md")
