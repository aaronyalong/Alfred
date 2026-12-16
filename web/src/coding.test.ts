import type { CodingSummary } from "./api/client";
import {
  blocks,
  byPattern,
  call,
  describeProblem,
  inline,
  outcome,
  pyRepr,
  verdict,
} from "./coding";

const summary = (fields: Partial<CodingSummary>): CodingSummary => ({
  id: "p1",
  title: "Two gifts on a budget",
  pattern: "two_pointers",
  pattern_label: "Two pointers",
  difficulty: "easy",
  submissions: 0,
  solved: false,
  ...fields,
});

test("values read as Python", () => {
  expect(pyRepr([1, "a", true, null, [2.5]])).toBe("[1, 'a', True, None, [2.5]]");
  expect(pyRepr("it's")).toBe(`"it's"`);
  expect(pyRepr('say "hi"')).toBe(`'say "hi"'`);
  expect(pyRepr("a\nb")).toBe("'a\\nb'");
  expect(call("best_pair", { args: [[10, 20], 25], expected: -1, explanation: "" })).toBe(
    "best_pair([10, 20], 25)",
  );
});

test("a statement has paragraphs, lists and inline code", () => {
  expect(blocks("First line\nsame paragraph.\n\n- one\n- two\n")).toEqual([
    { kind: "text", text: "First line same paragraph." },
    { kind: "list", items: ["one", "two"] },
  ]);
  expect(inline("Return `-1` if none.")).toEqual([
    { code: false, text: "Return " },
    { code: true, text: "-1" },
    { code: false, text: " if none." },
  ]);
});

test("problems group by pattern and say how far along they are", () => {
  const groups = byPattern([
    summary({ id: "a" }),
    summary({ id: "b", pattern: "stack", pattern_label: "Stack" }),
    summary({ id: "c" }),
  ]);
  expect(groups.map((g) => [g.label, g.problems.map((p) => p.id)])).toEqual([
    ["Two pointers", ["a", "c"]],
    ["Stack", ["b"]],
  ]);
  expect(describeProblem(summary({}))).toBe("Easy");
  expect(describeProblem(summary({ submissions: 2 }))).toBe("Easy · tried, not solved yet");
  expect(describeProblem(summary({ submissions: 2, solved: true }))).toBe("Easy · solved");
});

const ok = { passed: true, got: "1", error: null, stdout: "" };
const wrong = { passed: false, got: "2", error: null, stdout: "" };

test("a run's outcome and verdict", () => {
  expect(outcome({ error: null, results: [ok, ok] }, 2)).toEqual({ outcome: "passed", passed: 2 });
  expect(outcome({ error: null, results: [ok, wrong] }, 2)).toEqual({
    outcome: "failed",
    passed: 1,
  });
  expect(outcome({ error: "SyntaxError", results: [] }, 2)).toEqual({
    outcome: "error",
    passed: 0,
  });
  expect(outcome({ error: null, results: [], timedOut: true }, 2).outcome).toBe("timeout");

  expect(verdict({ error: null, results: [ok, ok] }, 2, true)).toBe(
    "Both examples pass. Submit to run the hidden tests too.",
  );
  expect(verdict({ error: null, results: [ok, ok, ok] }, 3, false)).toBe(
    "All 3 cases pass. Solved.",
  );
  expect(verdict({ error: null, results: [ok, wrong, ok] }, 3, false)).toBe("2 of 3 cases pass.");
  expect(verdict({ error: "x", results: [] }, 3, false)).toBe("Your code didn't run.");
});
