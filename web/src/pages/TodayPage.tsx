import { Link, useNavigate } from "react-router-dom";

import type { Step, TrackProgress } from "../api/client";
import { useCreateMix, useStartMock, useToday } from "../api/hooks";
import { AlfredSays } from "../components/Alfred";
import { Meter } from "../components/Meter";
import { ErrorNote, Loading, Pill } from "../components/Status";
import { MIX_QUESTIONS } from "../drills";
import { ACTION_LABELS, KIND_LABELS, costNote, progressLines, todayLine } from "../today";

/** Today: a short interview-prep plan worked out from the history, then each track's progress. */
export function TodayPage() {
  const today = useToday();

  return (
    <div className="stack">
      <div>
        <h1>Today</h1>
        <p className="subtitle">
          {new Date().toLocaleDateString(undefined, {
            weekday: "long",
            month: "long",
            day: "numeric",
          })}
        </p>
      </div>

      {!today.data ? (
        <Loading error={today.error} />
      ) : today.data.tracks.length === 0 && today.data.steps.length === 0 ? (
        <p className="muted">
          No interview prep is loaded. Run <code>alfred drills</code> to load it.
        </p>
      ) : (
        <>
          <AlfredSays tone="lit">
            <p className="alfred-line">{todayLine(today.data.steps)}</p>
          </AlfredSays>

          {today.data.steps.length > 0 && (
            <section className="stack-tight">
              <h2>Your plan</h2>
              <div className="card list">
                {today.data.steps.map((step) => (
                  <StepRow key={step.kind} step={step} />
                ))}
              </div>
            </section>
          )}

          <section className="stack-tight">
            <h2>Your progress</h2>
            <div className="course-grid">
              {today.data.tracks.map((track) => (
                <TrackCard key={track.id} track={track} />
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function StepRow({ step }: { step: Step }) {
  return (
    <div className="list-row">
      <div className="list-main">
        <span className="eyebrow">{KIND_LABELS[step.kind]}</span>
        <span className="list-title">{step.title}</span>
        <span className="small muted">
          {step.reason} <span className="mono">· {costNote(step)}</span>
        </span>
      </div>
      <div className="list-side">
        {step.done_today && <Pill tone="good">Done today</Pill>}
        <StepAction step={step} />
      </div>
    </div>
  );
}

/** Opens the step. A mixed set and a mock interview are made first, then opened. */
function StepAction({ step }: { step: Step }) {
  const navigate = useNavigate();
  const mix = useCreateMix(step.space_id);
  const mock = useStartMock(step.space_id);
  const label = (
    <>
      {step.done_today && step.kind !== "continue_mock" ? "Another" : ACTION_LABELS[step.kind]}
      <span className="visually-hidden">: {step.title}</span>
    </>
  );
  const className = step.done_today ? "button button-small" : "button button-primary button-small";

  if (step.kind === "mix" || step.kind === "mock") {
    const pending = mix.isPending || mock.isPending;
    const start = () =>
      step.kind === "mix"
        ? mix.mutate(MIX_QUESTIONS, { onSuccess: (set) => navigate(`/sets/${set.id}`) })
        : mock.mutate(step.problem_id!, { onSuccess: (made) => navigate(`/mock/${made.id}`) });
    return (
      <>
        <ErrorNote error={mix.error ?? mock.error} />
        <button type="button" className={className} disabled={pending} onClick={start}>
          {label}
        </button>
      </>
    );
  }
  const to =
    step.kind === "coding"
      ? `/coding/${step.target_id}`
      : step.kind === "continue_mock"
        ? `/mock/${step.target_id}`
        : `/sets/${step.target_id}`;
  return (
    <Link to={to} className={className}>
      {label}
    </Link>
  );
}

function TrackCard({ track }: { track: TrackProgress }) {
  return (
    <Link to={`/drills/${track.id}`} className="card course-card">
      <span className="course-name">{track.name}</span>
      <span className="stack-tight">
        <Meter right={track.right} answered={track.answered} total={track.questions} />
        <span className="course-meta progress-lines">
          {progressLines(track).map((line) => (
            <span key={line}>{line}</span>
          ))}
        </span>
      </span>
    </Link>
  );
}
