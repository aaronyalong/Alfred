"""Coding problems: LeetCode-style practice, with original problems written ahead of time.

A track may have a `coding/` folder with one `<id>.toml` per problem, listed in order by
`coding = [...]` in `track.toml`. Each has a statement, starter code, a reference solution,
visible examples and hidden tests.

The candidate's code runs in their own browser (Pyodide, Python compiled to WebAssembly), in
`web/src/coding/harness.py`, so Alfred never runs untrusted code on its server. The tests
run every reference solution through that same harness: a problem whose solution fails its
own tests never reaches the app.
"""

import json
import re
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class CodingError(Exception):
    """A track's coding problems break a rule. The message lists every problem found."""


class Pattern(StrEnum):
    """The technique a problem practises; problems are grouped by it."""

    HASHING = "hashing"
    TWO_POINTERS = "two_pointers"
    SLIDING_WINDOW = "sliding_window"
    STACK = "stack"
    BINARY_SEARCH = "binary_search"
    INTERVALS = "intervals"
    HEAP = "heap"
    BFS = "bfs"
    TOPOLOGICAL_SORT = "topological_sort"
    DYNAMIC_PROGRAMMING = "dynamic_programming"

    @property
    def label(self) -> str:
        return _PATTERN_LABELS[self]


_PATTERN_LABELS = {
    Pattern.HASHING: "Hashing",
    Pattern.TWO_POINTERS: "Two pointers",
    Pattern.SLIDING_WINDOW: "Sliding window",
    Pattern.STACK: "Stack",
    Pattern.BINARY_SEARCH: "Binary search",
    Pattern.INTERVALS: "Intervals",
    Pattern.HEAP: "Heap",
    Pattern.BFS: "Breadth-first search",
    Pattern.TOPOLOGICAL_SORT: "Topological sort",
    Pattern.DYNAMIC_PROGRAMMING: "Dynamic programming",
}


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class Compare(StrEnum):
    """How the harness compares a result with the expected one."""

    EXACT = "exact"
    UNORDERED = "unordered"  # a list whose order doesn't matter
    FLOAT = "float"  # numbers within a small tolerance


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Case(_Frozen):
    """One call of the function: its arguments, in order, and what it should return."""

    args: list[Any]
    expected: Any
    explanation: str = ""  # examples only: why this is the answer


class CodingProblem(_Frozen):
    id: str
    title: str
    pattern: Pattern
    difficulty: Difficulty
    function: str  # the name the candidate's code must define
    statement: str  # plain text; `backticks` mark code
    starter: str
    solution: str
    complexity: str  # of the reference solution, e.g. "O(n) time, O(1) extra space"
    hints: list[str] = Field(default_factory=list)  # shown one at a time, smallest first
    compare: Compare = Compare.EXACT
    examples: list[Case] = Field(min_length=1)  # shown with the statement
    tests: list[Case] = Field(min_length=3)  # hidden until run

    @model_validator(mode="after")
    def _check(self) -> "CodingProblem":
        errors: list[str] = []
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", self.function):
            errors.append(f"function {self.function!r} is not a Python name")
        definition = re.compile(rf"^def {re.escape(self.function)}\(", re.MULTILINE)
        for name, code in (("starter", self.starter), ("solution", self.solution)):
            if not definition.search(code):
                errors.append(f"the {name} doesn't define {self.function}()")
        for name in ("title", "statement", "complexity"):
            if not getattr(self, name).strip():
                errors.append(f"{name} is empty")
        if any(not case.explanation.strip() for case in self.examples):
            errors.append("every example needs an explanation")
        arity = {len(case.args) for case in [*self.examples, *self.tests]}
        if len(arity) > 1:
            errors.append(f"cases pass different numbers of arguments: {sorted(arity)}")
        if errors:
            raise ValueError("; ".join(errors))
        return self

    def cases(self) -> list[Case]:
        """Every case, examples first: what a submission runs."""
        return [*self.examples, *self.tests]


def read_coding(folder: Path, ids: list[str]) -> tuple[CodingProblem, ...]:
    """The problems named in track.toml, in that order, from `folder/coding/<id>.toml`."""
    directory = folder / "coding"
    files = {p.stem for p in directory.glob("*.toml")} if directory.is_dir() else set()
    errors = [
        f"coding/{name}.toml is not listed in track.toml" for name in sorted(files - set(ids))
    ]
    errors += [
        f"coding: {i} is listed twice in track.toml" for i in sorted(set(ids)) if ids.count(i) > 1
    ]

    problems: list[CodingProblem] = []
    for problem_id in ids:
        path = directory / f"{problem_id}.toml"
        if not path.exists():
            errors.append(f"coding/{problem_id}.toml is listed in track.toml but missing")
            continue
        try:
            entry = tomllib.loads(path.read_text(encoding="utf-8"))
            problem = CodingProblem.model_validate({"id": problem_id, **entry})
            json.dumps([c.model_dump() for c in problem.cases()])  # sent to the browser as JSON
        except (tomllib.TOMLDecodeError, TypeError, ValueError) as e:
            errors.append(f"coding/{problem_id}.toml: {_message(e)}")
            continue
        problems.append(problem)
    if errors:
        raise CodingError("\n".join(errors))
    return tuple(problems)


def _message(error: Exception) -> str:
    if isinstance(error, ValidationError):
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        return f"{where}: {first['msg']}" if where else first["msg"]
    return str(error)
