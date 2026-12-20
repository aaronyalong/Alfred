import { Link, useNavigate, useParams } from "react-router-dom";

import type { FullReport, PartResult } from "../api/client";
import { useFullInterview, useFullInterviews, useStartFullInterview } from "../api/hooks";
import { AlfredSays } from "../components/Alfred";
import { SpinnerIcon } from "../components/icons";
import { ErrorNote, Loading, Pill } from "../components/Status";
import {
  FULL_COST,
  PART_NOTES,
  PART_RATING_LABELS,
  currentPart,
  describeInterview,
  partPath,
  partState,
  totalMinutes,
} from "../full";
import { useTitle } from "../title";

const PARTS = [
  { kind: "coding", label: "Coding", minutes: 25 },
  { kind: "design", label: "System design", minutes: 25 },
  { kind: "behavioral", label: "About you", minutes: 15 },
] as const;

/** Where a full interview is started, with the ones taken before. */
export function FullInterviewStart() {
  useTitle("Full interview");
  const interviews = useFullInterviews();
  const start = useStartFullInterview();
  const navigate = useNavigate();
  const underWay = interviews.data?.find((r) => r.status === "under_way");
  const past = interviews.data?.filter((r) => r.status === "done") ?? [];

  function begin() {
    if (underWay && !window.confirm("End the interview under way and start a new one?")) return;
    start.mutate(undefined, {
      onSuccess: (report) => {
        const first = currentPart(report);
        navigate((first && partPath(first.part)) ?? `/interview/${report.id}`);
      },
    });
  }

  return (
    <div className="reading stack">
      <div>
        <nav aria-label="Breadcrumb" className="breadcrumb">
          <Link to="/drills">Interview prep</Link> / Full interview
        </nav>
        <h1>Full interview</h1>
        <p className="subtitle">
          Coding, system design and your own work, back to back, on a clock
        </p>
      </div>

      <AlfredSays tone="lit">
        <p className="alfred-line">
          I pick a coding problem you haven't solved, the design problem you've taken least and your
          latest About you round. Each part has its own clock, shown at the top of every page. You
          can finish a part early; running over is noted, not stopped. At the end you get one
          report.
        </p>
      </AlfredSays>

      <ol className="card list part-list">
        {PARTS.map((part, n) => (
          <li key={part.kind} className="list-row">
            <div className="list-main">
              <span className="list-title">
                {n + 1}. {part.label}
              </span>
              <span className="small muted">{PART_NOTES[part.kind]}</span>
            </div>
            <div className="list-side mono small muted">{part.minutes} min</div>
          </li>
        ))}
      </ol>

      <div className="row">
        <span className="small muted">
          About an hour · a part with nothing to ask yet is left out · API credit: {FULL_COST}
        </span>
        <button
          type="button"
          className="button button-primary"
          disabled={start.isPending}
          onClick={begin}
        >
          Start the interview
        </button>
      </div>
      <ErrorNote error={start.error} />

      {underWay && (
        <p className="notice-soft">
          An interview is under way.{" "}
          <Link to={`/interview/${underWay.id}`}>See where it stands</Link>.
        </p>
      )}

      <section className="stack-tight">
        <h2>Earlier interviews</h2>
        {!interviews.data ? (
          <Loading error={interviews.error} />
        ) : (
          <div className="card list">
            {past.length === 0 && <div className="empty">None yet.</div>}
            {past.map((report) => (
              <Link key={report.id} to={`/interview/${report.id}`} className="list-row">
                <div className="list-main">
                  <span className="list-title">
                    {report.parts.map((part) => part.title).join(" · ")}
                  </span>
                  <span className="small muted mono">{describeInterview(report)}</span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

/** One interview: where it stands while under way, and its report once over. */
export function FullInterviewPage() {
  const { interviewId = "" } = useParams();
  const interview = useFullInterview(interviewId);
  useTitle("Full interview");

  if (!interview.data) return <Loading error={interview.error} />;
  return <Report report={interview.data} />;
}

function Report({ report }: { report: FullReport }) {
  const done = report.status === "done";
  const date = new Date(report.created_at).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
  return (
    <div className="reading stack">
      <div>
        <nav aria-label="Breadcrumb" className="breadcrumb">
          <Link to="/drills">Interview prep</Link> / <Link to="/interview">Full interview</Link> /
          Report
        </nav>
        <h1>{done ? "Your interview report" : "Your interview so far"}</h1>
        <p className="subtitle">
          {date} · {report.parts.length} parts · {totalMinutes(report.parts)} minutes
        </p>
      </div>

      <AlfredSays tone="lit">
        <p className="alfred-line" role="status">
          {!done
            ? "The interview is still under way. The clock and the way on are at the top of the page."
            : report.pending
              ? "That's the interview done. I'm still writing part of the report: it fills in below."
              : (report.focus_next ?? "That's the interview done.")}
        </p>
      </AlfredSays>

      <div className="stack-tight">
        {report.parts.map((part, n) => (
          <PartCard key={n} part={part} number={n + 1} />
        ))}
      </div>

      {done && (
        <div className="row">
          <Link to="/">Back to today's plan</Link>
          <Link to="/interview" className="button">
            Another interview
          </Link>
        </div>
      )}
    </div>
  );
}

function PartCard({ part, number }: { part: PartResult; number: number }) {
  const state = partState(part);
  const path = partPath(part);
  return (
    <article className="card card-pad stack-tight part-card">
      <div className="row">
        <div>
          <span className="eyebrow">
            Part {number} · {part.label} · {part.minutes} min
          </span>
          <h2 className="part-title">{part.title}</h2>
        </div>
        {part.rating ? (
          <Pill
            tone={part.rating === "needs_work" ? "bad" : part.rating === "solid" ? "wait" : "good"}
          >
            {PART_RATING_LABELS[part.rating]}
          </Pill>
        ) : state === "under_way" ? (
          <Pill tone="wait">Under way</Pill>
        ) : state === "not_reached" ? (
          <span className="small muted">Not reached</span>
        ) : null}
      </div>
      {part.pending && (
        <p className="small muted thinking" role="status">
          <SpinnerIcon /> Still being written…
        </p>
      )}
      {part.lines.length > 0 && (
        <ul className="part-lines">
          {part.lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      {path && state !== "not_reached" && (
        <div>
          <Link to={path} className="small">
            {part.kind === "coding"
              ? "Open the problem"
              : part.kind === "design"
                ? "Open the interview and its scorecard"
                : "Open the round"}
          </Link>
        </div>
      )}
    </article>
  );
}
