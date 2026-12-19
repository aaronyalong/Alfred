"""Coding problems: LeetCode-style practice, with original problems written ahead of time.

A track may have a `coding/` folder with one `<id>.toml` per problem, listed in order by
`coding = [...]` in `track.toml`. Each has a statement, starter code, a reference solution,
visible examples, hidden tests and a speed test: one large input, made by code, that a
solution of the wrong complexity can't finish in time.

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
    LINKED_LIST = "linked_list"
    TREE = "tree"
    PREFIX_SUM = "prefix_sum"
    GREEDY = "greedy"
    DFS = "dfs"
    UNION_FIND = "union_find"
    BACKTRACKING = "backtracking"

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
    Pattern.LINKED_LIST: "Linked lists",
    Pattern.TREE: "Trees",
    Pattern.PREFIX_SUM: "Prefix sums",
    Pattern.GREEDY: "Greedy",
    Pattern.DFS: "Depth-first search",
    Pattern.UNION_FIND: "Union-find",
    Pattern.BACKTRACKING: "Backtracking",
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


class Shape(StrEnum):
    """What an argument or the result is. Cases write a linked list or a tree as a plain
    list; the harness builds the nodes before the call and flattens the result after it."""

    PLAIN = "plain"
    LINKED_LIST = "linked_list"  # [1, 2, 3] is 1 -> 2 -> 3
    TREE = "tree"  # level by level, with None where a child is missing


GAP = "null"  # how a file writes a tree's missing child: TOML has no null


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Case(_Frozen):
    """One call of the function: its arguments, in order, and what it should return."""

    args: list[Any]
    expected: Any
    explanation: str = ""  # examples only: why this is the answer


class Speed(_Frozen):
    """The speed test: one large input, built in the browser by the problem's own code, so
    nothing large is stored or sent. The reference solution gives the expected answer."""

    note: str  # the input in words, e.g. "100,000 tickets"
    make: str  # Python that defines make(), which returns the arguments as a list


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
    params: list[Shape] = Field(default_factory=list)  # one per argument; empty: all plain
    returns: Shape = Shape.PLAIN
    examples: list[Case] = Field(min_length=1)  # shown with the statement
    tests: list[Case] = Field(min_length=3)  # hidden until run
    speed: Speed | None = None

    @model_validator(mode="before")
    @classmethod
    def _gaps(cls, data: Any) -> Any:
        """A tree's missing children, written "null" in the files, become None."""
        if not isinstance(data, dict):
            return data
        params = list(data.get("params") or [])
        returns = data.get("returns", Shape.PLAIN)

        def gaps(value: Any) -> Any:
            if not isinstance(value, list):
                return value
            return [None if item == GAP else item for item in value]

        def fix(case: Any) -> Any:
            if not isinstance(case, dict):
                return case
            fixed = dict(case)
            if isinstance(case.get("args"), list):
                fixed["args"] = [
                    gaps(arg) if n < len(params) and params[n] == Shape.TREE else arg
                    for n, arg in enumerate(case["args"])
                ]
            if returns == Shape.TREE and "expected" in case:
                fixed["expected"] = gaps(case["expected"])
            return fixed

        fixed = dict(data)
        for name in ("examples", "tests"):
            if isinstance(data.get(name), list):
                fixed[name] = [fix(case) for case in data[name]]
        return fixed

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
        elif self.params and {len(self.params)} != arity:
            errors.append(f"params lists {len(self.params)} arguments; the cases pass {min(arity)}")
        if self.speed and not re.search(r"^def make\(\)", self.speed.make, re.MULTILINE):
            errors.append("the speed test doesn't define make()")
        if self.speed and not self.speed.note.strip():
            errors.append("the speed test's note is empty")
        if errors:
            raise ValueError("; ".join(errors))
        return self

    def cases(self) -> list[Case]:
        """Every case, examples first: what a submission runs."""
        return [*self.examples, *self.tests]

    def shapes(self) -> dict[str, Any]:
        """The harness's `shapes` argument."""
        return {"params": [s.value for s in self.params], "returns": self.returns.value}

    @property
    def checks(self) -> int:
        """What a submission is out of: every case, and the speed test if there is one."""
        return len(self.cases()) + (1 if self.speed else 0)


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
