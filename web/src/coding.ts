// Coding problems: how they're shown, and what a run's report means.
import type { Case, CodeReview, CodingSummary, Outcome, SubmissionOut } from "./api/client";
import { type Report, SPEED_LIMIT_MS, type SpeedReport } from "./coding/runner";

export const DIFFICULTY_LABELS = { easy: "Easy", medium: "Medium", hard: "Hard" } as const;

export const OUTCOME_LABELS: Record<Outcome, string> = {
  passed: "Passed",
  failed: "Failed",
  error: "Didn't run",
  timeout: "Too slow",
};

/** Problems grouped by pattern, in the order the track lists them. */
export function byPattern(
  problems: CodingSummary[],
): { label: string; problems: CodingSummary[] }[] {
  const groups = new Map<string, CodingSummary[]>();
  for (const problem of problems) {
    const group = groups.get(problem.pattern_label) ?? [];
    group.push(problem);
    groups.set(problem.pattern_label, group);
  }
  return [...groups].map(([label, problems]) => ({ label, problems }));
}

export function describeProblem(problem: CodingSummary): string {
  const parts: string[] = [DIFFICULTY_LABELS[problem.difficulty]];
  if (problem.due_again) parts.push("solved · due again");
  else if (problem.solved) parts.push("solved");
  else if (problem.submissions > 0) parts.push("tried, not solved yet");
  return parts.join(" · ");
}

export function solvedLine(problems: CodingSummary[]): string {
  const solved = problems.filter((p) => p.solved).length;
  return `${solved} of ${problems.length} solved`;
}

/** A value as Python would print it, so examples read like the code being written. */
export function pyRepr(value: unknown): string {
  if (value === null || value === undefined) return "None";
  if (typeof value === "boolean") return value ? "True" : "False";
  if (typeof value === "number") return String(value);
  if (typeof value === "string") return pyString(value);
  if (Array.isArray(value)) return `[${value.map(pyRepr).join(", ")}]`;
  if (typeof value === "object") {
    const items = Object.entries(value).map(([k, v]) => `${pyString(k)}: ${pyRepr(v)}`);
    return `{${items.join(", ")}}`;
  }
  return String(value);
}

function pyString(text: string): string {
  // Python's choice: single quotes, unless the text has one and no double quote.
  const quote = text.includes("'") && !text.includes('"') ? '"' : "'";
  const escaped = text
    .replaceAll("\\", "\\\\")
    .replaceAll("\n", "\\n")
    .replaceAll("\t", "\\t")
    .replaceAll(quote, `\\${quote}`);
  return `${quote}${escaped}${quote}`;
}

export function call(fn: string, testCase: Case): string {
  return `${fn}(${testCase.args.map(pyRepr).join(", ")})`;
}

// --- The statement --------------------------------------------------------------------------

export type Block = { kind: "text"; text: string } | { kind: "list"; items: string[] };

/** Paragraphs split by blank lines; a paragraph of "- " lines is a list. */
export function blocks(statement: string): Block[] {
  return statement
    .split(/\n\s*\n/)
    .map((p) => p.trim())
    .filter(Boolean)
    .map((p) => {
      const lines = p.split("\n");
      if (lines.every((line) => line.startsWith("- "))) {
        return { kind: "list", items: lines.map((line) => line.slice(2)) };
      }
      return { kind: "text", text: lines.join(" ") };
    });
}

/** Text with `backticks` marking code: alternating plain and code pieces. */
export function inline(text: string): { code: boolean; text: string }[] {
  return text
    .split("`")
    .map((piece, n) => ({ code: n % 2 === 1, text: piece }))
    .filter((piece) => piece.text);
}

// --- Runs -----------------------------------------------------------------------------------

/** The speed test's part of a submission: `undefined` when the problem has none, `null`
 * when it has one that didn't run because a case failed, "running", or its report. */
export type SpeedState = SpeedReport | "running" | null | undefined;

/** What a submission comes to, as recorded on the server: every case, then the speed test
 * as one more check. */
export function outcome(
  report: Report,
  cases: number,
  speed?: SpeedReport | null,
): { outcome: Outcome; passed: number; total: number } {
  const total = cases + (speed === undefined ? 0 : 1);
  const passed = report.results.filter((r) => r.passed).length;
  if (report.timedOut) return { outcome: "timeout", passed, total };
  if (report.error !== null) return { outcome: "error", passed: 0, total };
  if (passed < cases) return { outcome: "failed", passed, total };
  if (speed === undefined) return { outcome: "passed", passed, total };
  if (speed === null || speed.timedOut) return { outcome: "timeout", passed, total };
  if (speed.error !== null || !speed.passed) return { outcome: "failed", passed, total };
  return { outcome: "passed", passed: total, total };
}

export function verdict(
  report: Report,
  cases: number,
  examplesOnly: boolean,
  speed?: SpeedState,
): string {
  if (report.timedOut) {
    return "Stopped: it ran longer than the time limit. Look for a loop that never ends, or a slower approach than needed.";
  }
  if (report.error !== null) return "Your code didn't run.";
  const passed = report.results.filter((r) => r.passed).length;
  const what = examplesOnly ? "examples" : "cases";
  if (passed < cases) return `${passed} of ${cases} ${what} pass.`;
  if (examplesOnly) {
    const all =
      cases === 1
        ? "The example passes"
        : cases === 2
          ? "Both examples pass"
          : `All ${cases} examples pass`;
    return `${all}. Submit to run the hidden tests too.`;
  }
  if (speed === undefined || speed === null) return `All ${cases} cases pass. Solved.`;
  if (speed === "running") return `All ${cases} cases pass. Now the speed test…`;
  if (speed.timedOut) {
    return `All ${cases} cases pass, but the speed test was stopped after ${SPEED_LIMIT_MS / 1000} seconds. The answers are right; the approach is too slow for a large input.`;
  }
  if (speed.error !== null) {
    return `All ${cases} cases pass, but your code failed on the speed test's large input.`;
  }
  if (!speed.passed) {
    return `All ${cases} cases pass, but the answer for the speed test's large input is wrong.`;
  }
  return `All ${cases} cases and the speed test pass. Solved.`;
}

/** The speed test's line in the results. */
export function speedLine(speed: SpeedReport | "running"): string {
  if (speed === "running") return "Running…";
  if (speed.timedOut) return `Stopped after ${SPEED_LIMIT_MS / 1000} seconds.`;
  if (speed.error !== null) return "Your code raised an error.";
  if (!speed.passed) return "Finished, with the wrong answer.";
  return `Passed in ${formatSeconds(speed.seconds ?? 0)}.`;
}

export function formatSeconds(seconds: number): string {
  return seconds < 0.01 ? "under 0.01 s" : `${seconds.toFixed(2)} s`;
}

export function historyLine(submission: SubmissionOut): string {
  const label = OUTCOME_LABELS[submission.outcome];
  return submission.outcome === "error"
    ? label
    : `${label} · ${submission.passed}/${submission.total}`;
}

export function draftKey(problemId: string): string {
  return `alfred.code.${problemId}`;
}

// --- Alfred's review ------------------------------------------------------------------------

/** What a review costs on Haiku: the problem, the code and a short answer. */
export const REVIEW_COST = "under 1¢";

/** The review's first line: the code's complexity, and how it compares. */
export function complexityLine(review: CodeReview): string {
  return `Time ${review.time} · Space ${review.space}`;
}

/** How the approach compares with the reference. Code that didn't pass can still be on a
 * fast enough approach, and is told so without calling it as good as the reference. */
export function speedVerdict(review: CodeReview, passed = true): string {
  if (!review.optimal) return "Slower than the reference";
  return passed ? "As fast as the reference" : "Fast enough once it works";
}

/** Whether a submission's review is being written. */
export function reviewing(submission: SubmissionOut): boolean {
  return submission.review_status === "queued" || submission.review_status === "working";
}
