"""Runs a candidate's code against a problem's cases. Python, not TypeScript.

In the app it runs in the browser, in Pyodide inside a web worker (worker.ts); the worker
stops it if it runs too long. The Python tests run every reference solution through this same
file, so a problem's tests and the browser's verdicts can't drift apart.

Everything in and out is JSON text, so the worker never handles Python objects.
"""

import contextlib
import io
import json
import linecache
import math
import traceback
from typing import Any

FILENAME = "solution.py"  # what tracebacks call the candidate's code
MAX_OUTPUT = 2000  # characters of print() output kept per case
MAX_REPR = 300  # characters of a value shown in a result


def run(code: str, function: str, cases_json: str, compare: str) -> str:
    """Defines the code, then calls `function` once per case. Returns a JSON report:
    {"error": text if the code didn't load, "results": [one per case]}."""
    namespace: dict[str, Any] = {"__name__": "solution"}
    # So tracebacks can show the candidate's lines, as they would for a file.
    linecache.cache[FILENAME] = (len(code), None, code.splitlines(keepends=True), FILENAME)
    output = io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            exec(compile(code, FILENAME, "exec"), namespace)
    except BaseException as e:  # SyntaxError, SystemExit, anything
        if isinstance(e, KeyboardInterrupt):
            raise
        return json.dumps({"error": _traceback(e), "results": []})
    target = namespace.get(function)
    if not callable(target):
        return json.dumps({"error": f"Define a function called {function}().", "results": []})

    results = [_case(target, case, compare) for case in json.loads(cases_json)]
    return json.dumps({"error": None, "results": results})


def _case(target: Any, case: dict[str, Any], compare: str) -> dict[str, Any]:
    output = io.StringIO()
    result: dict[str, Any] = {"passed": False, "got": None, "error": None}
    try:
        with contextlib.redirect_stdout(output):
            got = target(*case["args"])  # fresh from JSON: no case sees another's changes
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        result["error"] = _traceback(e)
    else:
        result["got"] = _repr(got)
        result["passed"] = same(_plain(got), case["expected"], compare)
    printed = output.getvalue()
    result["stdout"] = printed[:MAX_OUTPUT] + ("…" if len(printed) > MAX_OUTPUT else "")
    return result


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
