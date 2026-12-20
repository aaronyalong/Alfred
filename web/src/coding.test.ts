import type { CodeReview, CodingSummary, SubmissionOut } from "./api/client";
import {
  blocks,
  byPattern,
  call,
  complexityLine,
  describeProblem,
  inline,
  outcome,
  pyRepr,
  reviewing,
  speedLine,
  speedVerdict,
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
  due_again: false,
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
  expect(describeProblem(summary({ submissions: 2, solved: true, due_again: true }))).toBe(
    "Easy · solved · due again",
  );
});

const ok = { passed: true, got: "1", error: null, stdout: "" };
const wrong = { passed: false, got: "2", error: null, stdout: "" };

test("a run's outcome and verdict", () => {
  expect(outcome({ error: null, results: [ok, ok] }, 2)).toEqual({
    outcome: "passed",
    passed: 2,
    total: 2,
  });
  expect(outcome({ error: null, results: [ok, wrong] }, 2)).toEqual({
    outcome: "failed",
    passed: 1,
    total: 2,
  });
  expect(outcome({ error: "SyntaxError", results: [] }, 2)).toEqual({
    outcome: "error",
    passed: 0,
    total: 2,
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

test("the speed test is one more check on a submission", () => {
  const cases = { error: null, results: [ok, ok] };
  const fast = { error: null, passed: true, seconds: 0.1234 };
  const stopped = { error: null, passed: false, seconds: null, timedOut: true };
  const raised = { error: "RecursionError", passed: false, seconds: null };
  const off = { error: null, passed: false, seconds: 0.2, got: "1", expected: "2" };

  expect(outcome(cases, 2, fast)).toEqual({ outcome: "passed", passed: 3, total: 3 });
  expect(outcome(cases, 2, stopped)).toEqual({ outcome: "timeout", passed: 2, total: 3 });
  expect(outcome(cases, 2, raised)).toEqual({ outcome: "failed", passed: 2, total: 3 });
  expect(outcome(cases, 2, off)).toEqual({ outcome: "failed", passed: 2, total: 3 });
  // A case failed, so the speed test never ran: it still counts in the total.
  expect(outcome({ error: null, results: [ok, wrong] }, 2, null)).toEqual({
    outcome: "failed",
    passed: 1,
    total: 3,
  });

  expect(verdict(cases, 2, false, "running")).toBe("All 2 cases pass. Now the speed test…");
  expect(verdict(cases, 2, false, fast)).toBe("All 2 cases and the speed test pass. Solved.");
  expect(verdict(cases, 2, false, stopped)).toMatch(/stopped after 5 seconds.*too slow/);
  expect(verdict(cases, 2, false, raised)).toMatch(/failed on the speed test's large input/);
  expect(verdict(cases, 2, false, off)).toMatch(/large input is wrong/);

  expect(speedLine("running")).toBe("Running…");
  expect(speedLine(fast)).toBe("Passed in 0.12 s.");
  expect(speedLine({ ...fast, seconds: 0.002 })).toBe("Passed in under 0.01 s.");
  expect(speedLine(stopped)).toBe("Stopped after 5 seconds.");
  expect(speedLine(raised)).toBe("Your code raised an error.");
  expect(speedLine(off)).toBe("Finished, with the wrong answer.");
});

test("a review says how fast the code is, and whether a review is on its way", () => {
  const review: CodeReview = {
    summary: "Correct and clear.",
    time: "O(n²)",
    space: "O(1)",
    optimal: false,
    went_well: [],
    to_improve: [],
    notes: [],
  };
  expect(complexityLine(review)).toBe("Time O(n²) · Space O(1)");
  expect(speedVerdict(review)).toBe("Slower than the reference");
  expect(speedVerdict({ ...review, optimal: true })).toBe("As fast as the reference");
  // A fast approach with a bug in it isn't as good as the reference yet.
  expect(speedVerdict({ ...review, optimal: true }, false)).toBe("Fast enough once it works");

  const submission: SubmissionOut = {
    id: "s1",
    outcome: "passed",
    passed: 3,
    total: 3,
    review_status: null,
    review: null,
    review_error: null,
    created_at: "2026-12-19T10:00:00Z",
  };
  expect(reviewing(submission)).toBe(false);
  expect(reviewing({ ...submission, review_status: "queued" })).toBe(true);
  expect(reviewing({ ...submission, review_status: "working" })).toBe(true);
  expect(reviewing({ ...submission, review_status: "ready", review })).toBe(false);
});
