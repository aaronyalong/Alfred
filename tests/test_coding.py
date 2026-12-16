import json
import runpy
from pathlib import Path
from typing import Any

import pytest

from alfred.coding import CodingError, CodingProblem, read_coding
from alfred.drills import load_tracks

# The harness the browser runs the candidate's code with (in Pyodide). The same file here.
HARNESS = runpy.run_path(str(Path(__file__).parents[1] / "web/src/coding/harness.py"))

PROBLEMS = [p for track in load_tracks() for p in track.coding]


def run(code: str, function: str, cases: list[dict[str, Any]], compare: str = "exact") -> Any:
    return json.loads(HARNESS["run"](code, function, json.dumps(cases), compare))


def run_problem(problem: CodingProblem, code: str) -> Any:
    cases = [c.model_dump() for c in problem.cases()]
    return run(code, problem.function, cases, problem.compare.value)


def test_there_are_built_in_problems() -> None:
    assert len(PROBLEMS) >= 10
    assert len({p.pattern for p in PROBLEMS}) >= 10


@pytest.mark.parametrize("problem", PROBLEMS, ids=lambda p: p.id)
def test_every_reference_solution_passes_its_own_cases(problem: CodingProblem) -> None:
    report = run_problem(problem, problem.solution)
    assert report["error"] is None
    failed = [(n, r["got"], r["error"]) for n, r in enumerate(report["results"]) if not r["passed"]]
    assert failed == []


@pytest.mark.parametrize("problem", PROBLEMS, ids=lambda p: p.id)
def test_the_starter_code_passes_none(problem: CodingProblem) -> None:
    report = run_problem(problem, problem.starter)
    assert report["error"] is None
    assert not any(r["passed"] for r in report["results"])


# --- The harness ------------------------------------------------------------------------------

DOUBLE = [{"args": [2], "expected": 4}, {"args": [5], "expected": 10}]


def test_right_and_wrong_answers_are_told_apart() -> None:
    report = run("def double(n):\n    return n * 2 if n < 5 else 0\n", "double", DOUBLE)
    assert [r["passed"] for r in report["results"]] == [True, False]
    assert report["results"][1]["got"] == "0"


def test_an_exception_shows_only_the_candidates_own_lines() -> None:
    code = "def double(n):\n    return helper(n)\n\ndef helper(n):\n    return n / 0\n"
    (first, _) = run(code, "double", DOUBLE)["results"]
    assert not first["passed"]
    assert "line 5, in helper" in first["error"]
    assert first["error"].endswith("ZeroDivisionError: division by zero")
    assert "harness" not in first["error"]


def test_code_that_does_not_load_is_an_error_for_the_whole_run() -> None:
    report = run("def double(n)\n    return n\n", "double", DOUBLE)
    assert report["results"] == []
    assert "SyntaxError" in report["error"]

    report = run("def twice(n):\n    return n * 2\n", "double", DOUBLE)
    assert report["error"] == "Define a function called double()."

    report = run("raise SystemExit(1)\n", "double", DOUBLE)
    assert "SystemExit" in report["error"]


def test_printed_output_is_kept_per_case() -> None:
    code = "def double(n):\n    print('got', n)\n    return n * 2\n"
    report = run(code, "double", DOUBLE)
    assert [r["stdout"] for r in report["results"]] == ["got 2\n", "got 5\n"]


def test_a_case_cannot_see_changes_another_case_made() -> None:
    code = "def total(xs):\n    xs.append(100)\n    return sum(xs)\n"
    cases = [{"args": [[1]], "expected": 101}, {"args": [[1]], "expected": 101}]
    assert all(r["passed"] for r in run(code, "total", cases)["results"])


def test_tuples_count_as_lists_but_bools_are_not_numbers() -> None:
    pair = [{"args": [], "expected": [1, 2]}]
    assert run("def f():\n    return (1, 2)\n", "f", pair)["results"][0]["passed"]
    yes = [{"args": [], "expected": True}]
    assert not run("def f():\n    return 1\n", "f", yes)["results"][0]["passed"]


def test_unordered_and_float_comparisons() -> None:
    cases = [{"args": [], "expected": [[1, 2], [3]]}]
    assert run("def f():\n    return [[3], [1, 2]]\n", "f", cases, "unordered")["results"][0][
        "passed"
    ]
    third = [{"args": [], "expected": 0.333333}]
    assert run("def f():\n    return 1 / 3\n", "f", third, "float")["results"][0]["passed"]
    assert not run("def f():\n    return 0.34\n", "f", third, "float")["results"][0]["passed"]


# --- The files ------------------------------------------------------------------------------------

GOOD = """\
title = "Double it"
pattern = "hashing"
difficulty = "easy"
function = "double"
complexity = "O(1)"
statement = "Return twice n."
starter = "def double(n):\\n    ..."
solution = "def double(n):\\n    return n * 2"

[[examples]]
args = [1]
expected = 2
explanation = "1 + 1"

[[tests]]
args = [2]
expected = 4

[[tests]]
args = [3]
expected = 6

[[tests]]
args = [0]
expected = 0
"""


def write(folder: Path, name: str, text: str) -> None:
    (folder / "coding").mkdir(exist_ok=True)
    (folder / "coding" / f"{name}.toml").write_text(text)


def test_problems_are_read_in_the_listed_order(tmp_path: Path) -> None:
    write(tmp_path, "b", GOOD)
    write(tmp_path, "a", GOOD.replace("Double it", "Double it again"))
    problems = read_coding(tmp_path, ["b", "a"])
    assert [(p.id, p.title) for p in problems] == [("b", "Double it"), ("a", "Double it again")]
    assert read_coding(tmp_path / "nothing", []) == ()


def test_broken_problems_are_refused_with_every_reason(tmp_path: Path) -> None:
    write(tmp_path, "unlisted", GOOD)
    write(tmp_path, "renamed", GOOD.replace('function = "double"', 'function = "triple"'))
    write(tmp_path, "few-tests", GOOD.split("[[tests]]")[0])
    with pytest.raises(CodingError) as caught:
        read_coding(tmp_path, ["renamed", "few-tests", "missing"])
    message = str(caught.value)
    assert "coding/unlisted.toml is not listed in track.toml" in message
    assert "the starter doesn't define triple()" in message
    assert "coding/few-tests.toml: tests" in message
    assert "coding/missing.toml is listed in track.toml but missing" in message
