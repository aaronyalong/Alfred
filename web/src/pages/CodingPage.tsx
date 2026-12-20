import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { Case, CodingDetail, SubmissionOut } from "../api/client";
import { useCodingProblem, useReviewSubmission, useSubmission, useSubmitCode } from "../api/hooks";
import { AlfredSays } from "../components/Alfred";
import { CodeEditor } from "../components/CodeEditor";
import { SpinnerIcon } from "../components/icons";
import { ErrorNote, Loading, Pill } from "../components/Status";
import {
  DIFFICULTY_LABELS,
  REVIEW_COST,
  type SpeedState,
  blocks,
  call,
  complexityLine,
  draftKey,
  historyLine,
  inline,
  outcome,
  pyRepr,
  reviewing,
  speedLine,
  speedVerdict,
  verdict,
} from "../coding";
import { type Report, SPEED_LIMIT_MS, type SpeedReport, runner } from "../coding/runner";
import { spacePath } from "../paths";
import { useTitle } from "../title";

type Run =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "running" }
  | { status: "failed"; message: string }
  | { status: "done"; report: Report; examplesOnly: boolean; cases: Case[]; speed: SpeedState };

/** A coding problem: the statement on one side, an editor and the results on the other.
 * The code runs in the browser; a submission's result is recorded on the server. */
export function CodingPage() {
  const { problemId = "" } = useParams();
  const problem = useCodingProblem(problemId);
  useTitle(problem.data && `Coding: ${problem.data.title}`);
  // Start loading Python while the statement is read. A failure shows on the first run.
  useEffect(() => void runner.load().catch(() => undefined), []);

  if (!problem.data) return <Loading error={problem.error} />;
  return <Workspace key={problem.data.id} problem={problem.data} />;
}

function Workspace({ problem }: { problem: CodingDetail }) {
  const [code, setCode] = useState(
    () => localStorage.getItem(draftKey(problem.id)) ?? problem.last_code ?? problem.starter,
  );
  const [run, setRun] = useState<Run>({ status: "idle" });
  const submit = useSubmitCode(problem.id, problem.space_id);
  const busy =
    run.status === "loading" ||
    run.status === "running" ||
    (run.status === "done" && run.speed === "running");

  // The submission a review is about: the one just made, else the last one on record.
  const latest = submit.data ?? problem.history[0];

  function edit(next: string) {
    setCode(next);
    localStorage.setItem(draftKey(problem.id), next);
  }

  function reset() {
    if (code !== problem.starter && !window.confirm("Replace your code with the starter code?")) {
      return;
    }
    edit(problem.starter);
  }

  async function execute(examplesOnly: boolean) {
    if (busy) return;
    const cases = examplesOnly ? problem.examples : [...problem.examples, ...problem.tests];
    try {
      if (!runner.loaded) {
        setRun({ status: "loading" });
        await runner.load();
      }
      setRun({ status: "running" });
      const shapes = { params: problem.params, returns: problem.returns };
      const report = await runner.run({
        code,
        function: problem.function,
        cases: cases.map((c) => ({ args: c.args, expected: c.expected })),
        compare: problem.compare,
        shapes,
      });
      if (examplesOnly) {
        setRun({ status: "done", report, examplesOnly, cases, speed: undefined });
        return;
      }
      // The speed test runs only once every case passes: a wrong answer comes first.
      const done = { status: "done", report, examplesOnly, cases } as const;
      let speed: SpeedReport | null | undefined = problem.speed ? null : undefined;
      const allPass = outcome(report, cases.length).outcome === "passed";
      if (problem.speed && allPass) {
        setRun({ ...done, speed: "running" });
        speed = await runner.speed({
          code,
          function: problem.function,
          solution: problem.solution,
          make: problem.speed.make,
          compare: problem.compare,
          shapes,
        });
      }
      setRun({ ...done, speed });
      submit.mutate({ code, ...outcome(report, cases.length, speed) });
    } catch (error) {
      setRun({ status: "failed", message: error instanceof Error ? error.message : String(error) });
    }
  }

  return (
    <div className="stack">
      <div>
        <nav aria-label="Breadcrumb" className="breadcrumb">
          <Link to="/drills">Interview prep</Link> /{" "}
          <Link to={spacePath("drills", problem.space_id)}>{problem.space_name}</Link> / Coding
        </nav>
        <h1>{problem.title}</h1>
        <div className="chips coding-tags">
          <span className="chip chip-accent">{problem.pattern_label}</span>
          <span className="chip">{DIFFICULTY_LABELS[problem.difficulty]}</span>
          {problem.solved && <Pill tone="good">Solved</Pill>}
        </div>
      </div>

      {problem.due_again && (
        <div className="card card-pad row again">
          <p className="small">
            You solved this a while ago, and it's due again. Solve it once more without looking at
            your old code.
          </p>
          <button
            type="button"
            className="button button-small"
            onClick={() => edit(problem.starter)}
          >
            Start from the starter code
          </button>
        </div>
      )}

      <div className="coding-layout">
        <div className="stack-tight coding-statement">
          <Statement text={problem.statement} />
          <h2 className="coding-heading">Examples</h2>
          {problem.examples.map((example, n) => (
            <div key={n} className="example">
              <pre className="code-block">
                {call(problem.function, example)}
                {"\n"}→ {pyRepr(example.expected)}
              </pre>
              <p className="small muted">{example.explanation}</p>
            </div>
          ))}
          {problem.speed && (
            <p className="small muted">
              <span className="eyebrow">Speed test</span> Once every case passes, your code runs on{" "}
              {problem.speed.note}, with {SPEED_LIMIT_MS / 1000} seconds to finish.
            </p>
          )}
          <Hints hints={problem.hints} />
          <details className="solution">
            <summary>Reference solution</summary>
            <p className="small muted">Try it yourself first. {problem.complexity}.</p>
            <pre className="code-block">{problem.solution}</pre>
          </details>
          {problem.history.length > 0 && (
            <div className="stack-tight">
              <h2 className="coding-heading">Your submissions</h2>
              <ul className="history">
                {problem.history.map((s) => (
                  <li key={s.id} className="small mono">
                    <span className={s.outcome === "passed" ? "good-text" : "muted"}>
                      {historyLine(s)}
                    </span>{" "}
                    <span className="muted">· {new Date(s.created_at).toLocaleString()}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>

        <div className="stack-tight coding-work">
          <CodeEditor
            label="Your code"
            value={code}
            onChange={edit}
            onRun={() => void execute(true)}
          />
          <div className="row">
            <span className="small muted">
              Runs in your browser · free · Ctrl+Enter runs the examples
            </span>
            <div className="actions">
              <button type="button" className="button button-small" onClick={reset}>
                Reset
              </button>
              <button
                type="button"
                className="button button-small"
                disabled={busy}
                onClick={() => void execute(true)}
              >
                Run examples
              </button>
              <button
                type="button"
                className="button button-primary button-small"
                disabled={busy}
                onClick={() => void execute(false)}
              >
                Submit
              </button>
            </div>
          </div>
          <ErrorNote error={submit.error} />
          <RunView run={run} problem={problem} />
          {latest && !busy && !submit.isPending && (
            <ReviewPanel key={latest.id} problemId={problem.id} submission={latest} />
          )}
        </div>
      </div>
    </div>
  );
}

function Statement({ text }: { text: string }) {
  return (
    <div className="statement">
      {blocks(text).map((block, n) =>
        block.kind === "list" ? (
          <ul key={n}>
            {block.items.map((item, i) => (
              <li key={i}>
                <Inline text={item} />
              </li>
            ))}
          </ul>
        ) : (
          <p key={n}>
            <Inline text={block.text} />
          </p>
        ),
      )}
    </div>
  );
}

function Inline({ text }: { text: string }) {
  return (
    <>
      {inline(text).map((piece, n) =>
        piece.code ? <code key={n}>{piece.text}</code> : <span key={n}>{piece.text}</span>,
      )}
    </>
  );
}

function Hints({ hints }: { hints: string[] }) {
  const [shown, setShown] = useState(0);
  if (hints.length === 0) return null;
  return (
    <div className="stack-tight">
      {hints.slice(0, shown).map((hint, n) => (
        <p key={n} className="hint small">
          <span className="eyebrow">Hint {n + 1}</span> {hint}
        </p>
      ))}
      {shown < hints.length && (
        <div>
          <button type="button" className="button button-small" onClick={() => setShown(shown + 1)}>
            {shown === 0 ? "Show a hint" : "Another hint"} ({hints.length - shown} left)
          </button>
        </div>
      )}
    </div>
  );
}

function RunView({ run, problem }: { run: Run; problem: CodingDetail }) {
  if (run.status === "idle") return null;
  if (run.status === "loading" || run.status === "running") {
    return (
      <p className="small muted thinking" role="status">
        <SpinnerIcon />{" "}
        {run.status === "loading"
          ? "Loading Python in your browser. The first time takes a few seconds."
          : "Running…"}
      </p>
    );
  }
  if (run.status === "failed") {
    return (
      <p className="error" role="alert">
        {run.message}
      </p>
    );
  }

  const { report, examplesOnly, cases, speed } = run;
  const casesPass =
    !report.timedOut && report.error === null && report.results.every((r) => r.passed);
  const speedPass = typeof speed !== "object" || speed === null || (speed.passed && !speed.error);
  const tone = speed === "running" ? "" : casesPass && speedPass ? " good" : " bad";
  return (
    <section className="card card-pad stack-tight results" aria-label="Results">
      <p className={`verdict${tone}`} role="status">
        {verdict(report, cases.length, examplesOnly, speed)}
      </p>
      {report.error !== null && <pre className="code-block code-error">{report.error}</pre>}
      <ol className="case-list">
        {report.results.map((result, n) => {
          const testCase = cases[n]!;
          const label =
            n < problem.examples.length
              ? `Example ${n + 1}`
              : `Test ${n - problem.examples.length + 1}`;
          return (
            <li key={n} className={result.passed ? "case passed" : "case failed"}>
              <div className="case-head">
                <span className="case-mark" aria-hidden="true">
                  {result.passed ? "✓" : "✗"}
                </span>
                <span className="case-label">
                  {label}
                  <span className="visually-hidden">{result.passed ? ", passed" : ", failed"}</span>
                </span>
                <code className="case-call">{call(problem.function, testCase)}</code>
              </div>
              {!result.passed && (
                <dl className="case-detail small">
                  <dt>Expected</dt>
                  <dd>
                    <code>{pyRepr(testCase.expected)}</code>
                  </dd>
                  {result.error === null ? (
                    <>
                      <dt>Got</dt>
                      <dd>
                        <code>{result.got}</code>
                      </dd>
                    </>
                  ) : (
                    <>
                      <dt>Error</dt>
                      <dd>
                        <pre className="code-block code-error">{result.error}</pre>
                      </dd>
                    </>
                  )}
                </dl>
              )}
              {result.stdout && (
                <pre className="code-block code-output" aria-label={`${label} printed`}>
                  {result.stdout}
                </pre>
              )}
            </li>
          );
        })}
      </ol>
      {speed && problem.speed && <SpeedView speed={speed} note={problem.speed.note} />}
    </section>
  );
}

function SpeedView({ speed, note }: { speed: SpeedReport | "running"; note: string }) {
  const running = speed === "running";
  const passed = !running && speed.passed && speed.error === null;
  return (
    <div className={running ? "case" : passed ? "case passed" : "case failed"}>
      <div className="case-head">
        <span className="case-mark" aria-hidden="true">
          {running ? <SpinnerIcon /> : passed ? "✓" : "✗"}
        </span>
        <span className="case-label">Speed test</span>
        <span className="small muted">{note}</span>
      </div>
      <p className="small speed-line">{speedLine(speed)}</p>
      {!running && speed.error !== null && (
        <pre className="code-block code-error">{speed.error}</pre>
      )}
      {!running && speed.error === null && !speed.passed && !speed.timedOut && (
        <dl className="case-detail small">
          <dt>Expected</dt>
          <dd>
            <code>{speed.expected}</code>
          </dd>
          <dt>Got</dt>
          <dd>
            <code>{speed.got}</code>
          </dd>
        </dl>
      )}
    </div>
  );
}

/** Alfred's review of the latest submission: asked for with a button, since it is a model
 * call, then shown here and kept with the submission. */
function ReviewPanel({ problemId, submission }: { problemId: string; submission: SubmissionOut }) {
  const ask = useReviewSubmission(problemId);
  // Watched from the moment a review exists: the submission in hand may be the copy from
  // before it was asked for.
  const polled = useSubmission(submission.review_status || ask.data ? submission.id : null);
  const current = polled.data ?? ask.data ?? submission;
  const review = current.review;

  if (!current.review_status || current.review_status === "failed") {
    return (
      <div className="card card-pad stack-tight review">
        <div className="row">
          <p className="small review-offer">
            Want a second pair of eyes? I'll read your last submission for complexity, edge cases
            and style.
          </p>
          <button
            type="button"
            className="button button-small"
            disabled={ask.isPending}
            onClick={() => ask.mutate(submission.id)}
          >
            {current.review_status === "failed" ? "Try the review again" : "Review my code"}
          </button>
        </div>
        <span className="small muted">API credit: {REVIEW_COST} a review</span>
        {current.review_error && (
          <p className="error" role="alert">
            {current.review_error}
          </p>
        )}
        <ErrorNote error={ask.error} />
      </div>
    );
  }
  if (reviewing(current) || !review) {
    return (
      <p className="small muted thinking" role="status">
        <SpinnerIcon /> Reading your code…
      </p>
    );
  }
  return (
    <section className="card card-pad stack-tight review" aria-label="Alfred's review">
      <AlfredSays>
        <p className="alfred-line" role="status">
          {review.summary}
        </p>
      </AlfredSays>
      <div className="chips">
        <span className="chip mono">{complexityLine(review)}</span>
        <Pill tone={review.optimal ? "good" : "wait"}>
          {speedVerdict(review, current.outcome === "passed")}
        </Pill>
      </div>
      <ReviewList title="What works" points={review.went_well} />
      <ReviewList title="What to change" points={review.to_improve} />
      {review.notes.map((note) => (
        <p key={note} className="small muted">
          {note}
        </p>
      ))}
    </section>
  );
}

function ReviewList({ title, points }: { title: string; points: string[] }) {
  if (points.length === 0) return null;
  return (
    <div>
      <span className="eyebrow">{title}</span>
      <ul className="review-points">
        {points.map((point) => (
          <li key={point}>
            <Inline text={point} />
          </li>
        ))}
      </ul>
    </div>
  );
}
