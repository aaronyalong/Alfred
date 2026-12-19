"""Runs a candidate's code against a problem's cases. Python, not TypeScript.

In the app it runs in the browser, in Pyodide inside a web worker (worker.ts); the worker
stops it if it runs too long. The Python tests run every reference solution through this same
file, so a problem's tests and the browser's verdicts can't drift apart.

Everything in and out is JSON text, so the worker never handles Python objects. `shapes` is
{"params": [...], "returns": ...}, naming which arguments and results are a "linked_list" or
a "tree"; those are lists in the JSON and nodes in the call.
"""

import contextlib
import io
import json
import linecache
import math
import time
import traceback
from collections import deque
from typing import Any

FILENAME = "solution.py"  # what tracebacks call the candidate's code
MAX_OUTPUT = 2000  # characters of print() output kept per case
MAX_REPR = 300  # characters of a value shown in a result
MAX_NODES = 1_000_000  # a returned list or tree with more nodes than this has a cycle


class ListNode:
    """A linked list's node. A problem's cases write a list as [1, 2, 3]: 1 -> 2 -> 3."""

    def __init__(self, val: Any = 0, next: Any = None) -> None:
        self.val = val
        self.next = next

    def __repr__(self) -> str:
        return f"ListNode({self.val!r})"


class TreeNode:
    """A binary tree's node. Cases write a tree level by level, None where a child is missing."""

    def __init__(self, val: Any = 0, left: Any = None, right: Any = None) -> None:
        self.val = val
        self.left = left
        self.right = right

    def __repr__(self) -> str:
        return f"TreeNode({self.val!r})"


class _Refused(Exception):
    """What the function returned isn't the kind of thing the problem asks for."""


def run(code: str, function: str, cases_json: str, compare: str, shapes_json: str = "{}") -> str:
    """Defines the code, then calls `function` once per case. Returns a JSON report:
    {"error": text if the code didn't load, "results": [one per case]}."""
    target, error = _load(code, function)
    if error is not None:
        return json.dumps({"error": error, "results": []})
    shapes = json.loads(shapes_json)
    results = [_case(target, case, compare, shapes) for case in json.loads(cases_json)]
    return json.dumps({"error": None, "results": results})


def speed(
    code: str, function: str, solution: str, make: str, compare: str, shapes_json: str = "{}"
) -> str:
    """The speed test: one large input, timed. The problem's make() builds the arguments and
    its reference solution gives the expected answer. Returns a JSON report:
    {"error": text if the code didn't load or raised, "passed", "seconds", "got", "expected"}.
    Code that is too slow never returns: the worker stops it."""
    shapes = json.loads(shapes_json)
    maker: dict[str, Any] = {}
    exec(compile(make, "make.py", "exec"), maker)  # the problem's own code, not the candidate's
    args_json = json.dumps(maker["make"]())  # as text, so each call gets its own copy
    reference, _ = _load(solution, function, name="reference.py")
    built, nodes = _build(json.loads(args_json), shapes)
    try:
        expected = _flatten(reference(*built), shapes)
    finally:
        _unchain(nodes)

    report: dict[str, Any] = {"error": None, "passed": False, "seconds": None}
    target, report["error"] = _load(code, function)
    if report["error"] is not None:
        return json.dumps(report)
    built, nodes = _build(json.loads(args_json), shapes)
    started = time.perf_counter()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            got = target(*built)
        report["seconds"] = round(time.perf_counter() - started, 3)
        got = _flatten(got, shapes)
    except _Refused as e:
        report["error"] = str(e)
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        report["error"] = _traceback(e)
    else:
        report["passed"] = same(_plain(got), expected, compare)
        report["got"] = _repr(got)
        report["expected"] = _repr(expected)
    finally:
        _unchain(nodes)
    return json.dumps(report)


def _load(code: str, function: str, name: str = FILENAME) -> tuple[Any, str | None]:
    """Runs the code and finds the function: (the function, None) or (None, the error)."""
    namespace: dict[str, Any] = {"__name__": "solution", "ListNode": ListNode, "TreeNode": TreeNode}
    # So tracebacks can show the candidate's lines, as they would for a file.
    linecache.cache[name] = (len(code), None, code.splitlines(keepends=True), name)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(code, name, "exec"), namespace)
    except BaseException as e:  # SyntaxError, SystemExit, anything
        if isinstance(e, KeyboardInterrupt):
            raise
        return None, _traceback(e)
    target = namespace.get(function)
    if not callable(target):
        return None, f"Define a function called {function}()."
    return target, None


def _case(
    target: Any, case: dict[str, Any], compare: str, shapes: dict[str, Any]
) -> dict[str, Any]:
    output = io.StringIO()
    result: dict[str, Any] = {"passed": False, "got": None, "error": None}
    built, nodes = _build(case["args"], shapes)  # fresh from JSON: no case sees another's changes
    try:
        with contextlib.redirect_stdout(output):
            got = target(*built)
        got = _flatten(got, shapes)
    except _Refused as e:
        result["error"] = str(e)
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        result["error"] = _traceback(e)
    else:
        result["got"] = _repr(got)
        result["passed"] = same(_plain(got), case["expected"], compare)
    finally:
        _unchain(nodes)
    printed = output.getvalue()
    result["stdout"] = printed[:MAX_OUTPUT] + ("…" if len(printed) > MAX_OUTPUT else "")
    return result


# --- Linked lists and trees -----------------------------------------------------------------


def _build(args: list[Any], shapes: dict[str, Any]) -> tuple[list[Any], list[ListNode]]:
    """The arguments as the function takes them: a list becomes nodes where the problem says.
    Also every linked-list node made, for _unchain."""
    params = shapes.get("params") or []
    nodes: list[ListNode] = []
    built: list[Any] = []
    for n, arg in enumerate(args):
        shape = params[n] if n < len(params) else "plain"
        if shape == "linked_list":
            built.append(_linked(arg, nodes))
        elif shape == "tree":
            built.append(_tree(arg))
        else:
            built.append(arg)
    return built, nodes


def _flatten(value: Any, shapes: dict[str, Any]) -> Any:
    """What the function returned, as the cases write it: nodes become a list again."""
    returns = shapes.get("returns")
    if returns == "linked_list":
        return _unlinked(value)
    if returns == "tree":
        return _untree(value)
    return value


def _linked(values: list[Any], nodes: list[ListNode]) -> ListNode | None:
    head = None
    for value in reversed(values):
        head = ListNode(value, head)
        nodes.append(head)
    return head


def _unchain(nodes: list[Any]) -> None:
    """Cuts every node loose from the next. Python frees a chain of objects by nesting one
    call per object, and in the browser a list of 100,000 nodes overflows the stack that way.
    Cut apart, the nodes are freed one at a time."""
    for node in nodes:
        with contextlib.suppress(Exception):
            node.next = None


def _unlinked(head: Any) -> list[Any]:
    values: list[Any] = []
    nodes: list[Any] = []
    try:
        while head is not None:
            if not hasattr(head, "val") or not hasattr(head, "next"):
                raise _Refused(
                    "Return the list's first node (a ListNode), or None for an empty list."
                )
            values.append(head.val)
            nodes.append(head)
            if len(values) > MAX_NODES:
                raise _Refused(
                    "The list you returned never ends: a node points back into the list."
                )
            head = head.next
    finally:
        _unchain(nodes)  # the values are read: the nodes the candidate made can go too
    return values


def _tree(values: list[Any]) -> TreeNode | None:
    if not values or values[0] is None:
        return None
    root = TreeNode(values[0])
    parents, n = deque([root]), 1
    while n < len(values):
        parent = parents.popleft()
        for side in ("left", "right"):
            if n < len(values) and values[n] is not None:
                child = TreeNode(values[n])
                setattr(parent, side, child)
                parents.append(child)
            n += 1
    return root


def _untree(root: Any) -> list[Any]:
    values: list[Any] = []
    nodes, seen = deque([root]), 0
    while nodes:
        node = nodes.popleft()
        if node is None:
            values.append(None)
            continue
        if not all(hasattr(node, name) for name in ("val", "left", "right")):
            raise _Refused("Return the tree's root (a TreeNode), or None for an empty tree.")
        seen += 1
        if seen > MAX_NODES:
            raise _Refused("The tree you returned never ends: a node points back into the tree.")
        values.append(node.val)
        nodes.extend((node.left, node.right))
    while values and values[-1] is None:
        values.pop()
    return values


def same(got: Any, expected: Any, compare: str) -> bool:
    if compare == "unordered":
        if not isinstance(got, list) or not isinstance(expected, list):
            return False
        return sorted(map(_key, got)) == sorted(map(_key, expected))
    if compare == "float":
        return _close(got, expected)
    return _equal(got, expected)


def _equal(got: Any, expected: Any) -> bool:
    # True == 1 in Python; a problem that wants a bool should get one.
    if isinstance(got, bool) != isinstance(expected, bool):
        return False
    if isinstance(got, list) and isinstance(expected, list):
        return len(got) == len(expected) and all(map(_equal, got, expected))
    return got == expected


def _close(got: Any, expected: Any) -> bool:
    if isinstance(got, list) and isinstance(expected, list):
        return len(got) == len(expected) and all(map(_close, got, expected))
    numbers = (int, float)
    if isinstance(got, numbers) and isinstance(expected, numbers):
        if isinstance(got, bool) or isinstance(expected, bool):
            return got is expected
        return math.isclose(got, expected, rel_tol=1e-6, abs_tol=1e-6)
    return _equal(got, expected)


def _plain(value: Any) -> Any:
    """Tuples become lists, as JSON has no tuples: returning (1, 2) for [1, 2] is fine."""
    if isinstance(value, tuple | list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def _key(value: Any) -> str:
    return json.dumps(_plain(value), sort_keys=True, default=repr)


def _repr(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= MAX_REPR else text[:MAX_REPR] + "…"


def _traceback(error: BaseException) -> str:
    """The error with only the candidate's own lines: not the harness's."""
    frames = [f for f in traceback.extract_tb(error.__traceback__) if f.filename == FILENAME]
    lines = traceback.format_list(frames)
    if isinstance(error, SyntaxError) and error.filename == FILENAME:
        lines = []  # format_exception_only shows the line and a caret
    text = "".join(lines + traceback.format_exception_only(error)).rstrip()
    return text.replace(f'  File "{FILENAME}", ', "")
