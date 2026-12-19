import json
import runpy
from pathlib import Path
from typing import Any

import pytest

from alfred.coding import CodingError, CodingProblem, Difficulty, Shape, read_coding
from alfred.drills import load_tracks

# The harness the browser runs the candidate's code with (in Pyodide). The same file here.
HARNESS = runpy.run_path(str(Path(__file__).parents[1] / "web/src/coding/harness.py"))

PROBLEMS = [p for track in load_tracks() for p in track.coding]


def run(
    code: str,
    function: str,
    cases: list[dict[str, Any]],
    compare: str = "exact",
    shapes: dict[str, Any] | None = None,
) -> Any:
    report = HARNESS["run"](code, function, json.dumps(cases), compare, json.dumps(shapes or {}))
    return json.loads(report)


def run_problem(problem: CodingProblem, code: str) -> Any:
    cases = [c.model_dump() for c in problem.cases()]
    return run(code, problem.function, cases, problem.compare.value, problem.shapes())


def speed(problem: CodingProblem, code: str) -> Any:
    assert problem.speed
    report = HARNESS["speed"](
        code,
        problem.function,
        problem.solution,
        problem.speed.make,
        problem.compare.value,
        json.dumps(problem.shapes()),
    )
    return json.loads(report)


def test_there_are_built_in_problems() -> None:
    assert len(PROBLEMS) >= 22
    assert len({p.pattern for p in PROBLEMS}) >= 17
    assert {p.difficulty for p in PROBLEMS} == set(Difficulty)


@pytest.mark.parametrize("problem", PROBLEMS, ids=lambda p: p.id)
def test_every_reference_solution_passes_its_own_cases(problem: CodingProblem) -> None:
    report = run_problem(problem, problem.solution)
    assert report["error"] is None
    failed = [(n, r["got"], r["error"]) for n, r in enumerate(report["results"]) if not r["passed"]]
    assert failed == []


@pytest.mark.parametrize("problem", PROBLEMS, ids=lambda p: p.id)
def test_the_starter_code_does_not_pass(problem: CodingProblem) -> None:
    report = run_problem(problem, problem.starter)
    assert report["error"] is None
    passed = [r["passed"] for r in report["results"]]
    if problem.returns is Shape.PLAIN:
        assert not any(passed)
    else:
        # Returning nothing is the right answer for an empty list or tree, and only for that.
        assert [c.expected for c, ok in zip(problem.cases(), passed, strict=True) if ok] == [[]]


@pytest.mark.parametrize("problem", PROBLEMS, ids=lambda p: p.id)
def test_every_problem_has_a_speed_test_its_reference_passes_quickly(
    problem: CodingProblem,
) -> None:
    report = speed(problem, problem.solution)
    assert (report["error"], report["passed"]) == (None, True)
    # The browser allows several seconds and is a few times slower than this.
    assert report["seconds"] < 1

    made: dict[str, Any] = {}
    exec(problem.speed.make, made)  # type: ignore[union-attr]
    args = made["make"]()
    assert args == made["make"]()  # the same input every time
    assert len(args) == len(problem.examples[0].args)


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


# --- Linked lists and trees -----------------------------------------------------------------

LIST = {"params": ["linked_list"], "returns": "linked_list"}
TREE = {"params": ["tree"], "returns": "tree"}


def test_a_linked_list_is_nodes_in_the_call_and_a_list_in_the_cases() -> None:
    code = (
        "def tail(head: ListNode | None) -> ListNode | None:\n"
        "    print(head)\n"
        "    return head.next if head else None\n"
    )
    cases = [{"args": [[1, 2, 3]], "expected": [2, 3]}, {"args": [[]], "expected": []}]
    first, second = run(code, "tail", cases, shapes=LIST)["results"]
    assert (first["passed"], first["got"], first["stdout"]) == (True, "[2, 3]", "ListNode(1)\n")
    assert second["passed"]

    # The candidate's own node class works too: only its fields matter.
    own = (
        "class ListNode:\n"
        "    def __init__(self, val=0, next=None):\n"
        "        self.val, self.next = val, next\n\n"
        "def tail(head):\n"
        "    return ListNode(9, head.next)\n"
    )
    (result,) = run(own, "tail", [{"args": [[1, 2]], "expected": [9, 2]}], shapes=LIST)["results"]
    assert result["passed"]


def test_a_lists_nodes_are_cut_apart_once_the_result_is_read() -> None:
    # Freed as one chain, 100,000 nodes overflow the stack in the browser.
    namespace = HARNESS["run"].__globals__
    nodes: list[Any] = []
    head = namespace["_linked"]([1, 2, 3], nodes)
    assert namespace["_unlinked"](head) == [1, 2, 3]
    assert [node.next for node in nodes] == [None, None, None]


def test_a_tree_is_written_level_by_level_with_gaps() -> None:
    code = (
        "def mirror(root: TreeNode | None) -> TreeNode | None:\n"
        "    if root:\n"
        "        root.left, root.right = mirror(root.right), mirror(root.left)\n"
        "    return root\n"
    )
    cases = [
        {"args": [[1, 2, 3, None, 4]], "expected": [1, 3, 2, None, None, 4]},
        {"args": [[]], "expected": []},
        {"args": [[1, None, 2, None, 3]], "expected": [1, 2, None, 3]},
    ]
    report = run(code, "mirror", cases, shapes=TREE)
    assert [r["passed"] for r in report["results"]] == [True, True, True]
    assert report["results"][0]["got"] == "[1, 3, 2, None, None, 4]"


def test_returning_the_wrong_kind_of_thing_or_a_cycle_is_explained() -> None:
    case = [{"args": [[1, 2]], "expected": [1, 2]}]
    (result,) = run("def f(head):\n    return [1, 2]\n", "f", case, shapes=LIST)["results"]
    assert not result["passed"]
    assert result["error"].startswith("Return the list's first node")

    (result,) = run("def f(root):\n    return 5\n", "f", case, shapes=TREE)["results"]
    assert result["error"].startswith("Return the tree's root")

    loop = "def f(head):\n    head.next.next = head\n    return head\n"
    HARNESS["run"].__globals__["MAX_NODES"] = 50
    try:
        (result,) = run(loop, "f", case, shapes=LIST)["results"]
    finally:
        HARNESS["run"].__globals__["MAX_NODES"] = 1_000_000
    assert result["error"].startswith("The list you returned never ends")


# --- The speed test ---------------------------------------------------------------------------

MAKE = "def make():\n    return [list(range(1000))]\n"
TOTAL = "def total(xs):\n    return sum(xs)\n"


def run_speed(code: str, shapes: dict[str, Any] | None = None, make: str = MAKE) -> Any:
    reference = TOTAL if shapes is None else "def total(head):\n    return head\n"
    report = HARNESS["speed"](code, "total", reference, make, "exact", json.dumps(shapes or {}))
    return json.loads(report)


def test_the_speed_test_checks_the_answer_against_the_reference_and_times_it() -> None:
    report = run_speed("def total(xs):\n    print('x' * 10)\n    return 499500\n")
    assert (report["error"], report["passed"]) == (None, True)
    assert 0 <= report["seconds"] < 1

    report = run_speed("def total(xs):\n    return 1\n")
    assert (report["passed"], report["got"], report["expected"]) == (False, "1", "499500")


def test_the_speed_test_reports_code_that_fails_on_the_large_input() -> None:
    report = run_speed("def total(xs):\n    return total(xs)\n")
    assert not report["passed"]
    assert report["error"].endswith("RecursionError: maximum recursion depth exceeded")

    assert "SyntaxError" in run_speed("def total(xs)\n")["error"]
    assert run_speed("x = 1\n")["error"] == "Define a function called total()."


def test_the_speed_test_builds_nodes_and_gives_each_side_its_own_copy() -> None:
    # The reference returns the list as it is; a candidate that cuts it short is wrong, and
    # neither sees what the other did to its nodes.
    cut = "def total(head):\n    head.next = None\n    return head\n"
    assert run_speed(cut, shapes=LIST)["got"] == "[0]"
    assert run_speed("def total(head):\n    return head\n", shapes=LIST)["passed"]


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


TREE_PROBLEM = (
    GOOD.replace('function = "double"', 'function = "double"\nparams = ["tree"]\nreturns = "tree"')
    .replace("args = [1]\nexpected = 2", 'args = [[1, "null", 2]]\nexpected = [2, 4, "null"]')
    .replace("args = [2]", "args = [[2]]")
    .replace("args = [3]", "args = [[3]]")
    .replace("args = [0]", "args = [[0]]")
)


def test_a_trees_missing_children_are_written_null_in_the_files(tmp_path: Path) -> None:
    write(tmp_path, "tree", TREE_PROBLEM)
    (problem,) = read_coding(tmp_path, ["tree"])
    assert problem.examples[0].args == [[1, None, 2]]
    assert problem.examples[0].expected == [2, 4, None]
    assert problem.shapes() == {"params": ["tree"], "returns": "tree"}
    # Reading it back from the database's copy changes nothing.
    assert CodingProblem.model_validate(problem.model_dump(mode="json")) == problem

    # Without the shape, "null" is just a string.
    write(tmp_path, "plain", GOOD.replace("args = [1]", 'args = ["null"]'))
    _, plain = read_coding(tmp_path, ["tree", "plain"])
    assert plain.examples[0].args == ["null"]


SPEED = """
[speed]
note = "a big number"
make = "def make():\\n    return [10**6]"
"""


def test_a_speed_test_counts_as_one_more_check(tmp_path: Path) -> None:
    write(tmp_path, "plain", GOOD)
    write(tmp_path, "timed", GOOD + SPEED)
    plain, timed = read_coding(tmp_path, ["plain", "timed"])
    assert (plain.speed, plain.checks) == (None, 4)
    assert timed.speed and timed.speed.note == "a big number"
    assert timed.checks == 5
    assert speed(timed, timed.solution)["passed"]


def test_shapes_and_speed_tests_that_do_not_fit_are_refused(tmp_path: Path) -> None:
    two = GOOD.replace('function = "double"', 'function = "double"\nparams = ["tree", "plain"]')
    write(tmp_path, "arity", two)
    write(tmp_path, "no-make", GOOD + SPEED.replace("def make()", "def build()"))
    with pytest.raises(CodingError) as caught:
        read_coding(tmp_path, ["arity", "no-make"])
    message = str(caught.value)
    assert "params lists 2 arguments; the cases pass 1" in message
    assert "the speed test doesn't define make()" in message
