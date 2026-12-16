// Coding problems: how they're shown, and what a run's report means.
import type { Case, CodingSummary, Outcome, SubmissionOut } from "./api/client";
import type { Report } from "./coding/runner";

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
  if (problem.solved) parts.push("solved");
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

/** What a run of every case comes to, as recorded on the server. */
export function outcome(report: Report, total: number): { outcome: Outcome; passed: number } {
  const passed = report.results.filter((r) => r.passed).length;
  if (report.timedOut) return { outcome: "timeout", passed };
  if (report.error !== null) return { outcome: "error", passed: 0 };
  return { outcome: passed === total ? "passed" : "failed", passed };
}

export function verdict(report: Report, cases: number, examplesOnly: boolean): string {
  if (report.timedOut) {
    return "Stopped: it ran longer than the time limit. Look for a loop that never ends, or a slower approach than needed.";
  }
  if (report.error !== null) return "Your code didn't run.";
  const passed = report.results.filter((r) => r.passed).length;
  const what = examplesOnly ? "examples" : "cases";
  if (passed === cases && !examplesOnly) return `All ${cases} cases pass. Solved.`;
  if (passed === cases) {
    const all =
      cases === 1
        ? "The example passes"
        : cases === 2
          ? "Both examples pass"
          : `All ${cases} examples pass`;
    return `${all}. Submit to run the hidden tests too.`;
  }
  return `${passed} of ${cases} ${what} pass.`;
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
