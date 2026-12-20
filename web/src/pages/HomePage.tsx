import { type ReactNode, useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { Step, Today, TrackProgress } from "../api/client";
import { useCreateMix, useSpaces, useStartMock, useToday } from "../api/hooks";
import { AlfredCore } from "../components/Alfred";
import { ErrorNote, Loading, Pill } from "../components/Status";
import { MIX_QUESTIONS } from "../drills";
import { percent, plural } from "../quiz";
import { useTitle } from "../title";
import {
  KIND_LABELS,
  cardTitle,
  costNote,
  headline,
  ringArcs,
  shortLabel,
  sideSteps,
  startsMix,
  pulse,
  startLine,
  totals,
  trackColor,
  weekDays,
} from "../today";

/** Home: Alfred in the middle saying what to do today, the plan's cards around it, and
 * courses, interview prep and weak spots below. */
export function HomePage() {
  const today = useToday();
  useTitle(null);
  if (!today.data) return <Loading error={today.error} />;
  const data = today.data;

  return (
    <div className="stack home">
      <section className="hub">
        <HubLinks />
        <div className="hub-side">
          <ProgressCard tracks={data.tracks} />
          <ActivityCard today={data} />
        </div>
        <Center steps={data.steps} />
        <div className="hub-side">
          {sideSteps(data.steps).map((step) => (
            <StepCard key={step.kind} step={step} />
          ))}
        </div>
      </section>

      <div className="home-panels">
        <CoursesPanel />
        <PrepPanel tracks={data.tracks} />
      </div>
      <WeakSpots today={data} />
    </div>
  );
}

/** The dashed lines from Alfred to the cards: decoration, on wide screens only. */
function HubLinks() {
  const line = { fill: "none", strokeWidth: 1.5, strokeDasharray: "4 6" } as const;
  return (
    <svg className="hub-links" viewBox="0 0 1000 600" preserveAspectRatio="none" aria-hidden="true">
      <g stroke="var(--brand)" strokeOpacity="0.55">
        <path d="M385 150 C345 155 320 175 265 175" {...line} vectorEffect="non-scaling-stroke" />
        <path d="M405 225 C360 290 320 400 265 400" {...line} vectorEffect="non-scaling-stroke" />
      </g>
      <g stroke="var(--lilac)" strokeOpacity="0.6">
        <path d="M615 150 C655 155 680 175 735 175" {...line} vectorEffect="non-scaling-stroke" />
        <path d="M595 225 C640 290 680 400 735 400" {...line} vectorEffect="non-scaling-stroke" />
      </g>
    </svg>
  );
}

// --- The center: Alfred, what it says, and the plan as numbered buttons -------------------------

function Center({ steps }: { steps: Step[] }) {
  const line = startLine(steps);
  return (
    <div className="hero hub-center">
      <div className="status-line">
        <span className="status-dot" aria-hidden="true" />
        ALFRED · READY
      </div>
      <AlfredCore />
      <div className="bubble">
        <h1>{headline(steps, new Date().getHours())}</h1>
        <p>
          {line.lead}
          {line.focus && <strong className="bubble-focus">{line.focus}</strong>}
          {line.rest}
        </p>
      </div>
      {steps.length === 0 ? (
        <p className="small muted">
          No interview prep is loaded. Run <code>alfred drills</code> to load it.
        </p>
      ) : (
        <div className="hero-actions">
          {steps.map((step, n) => (
            <StepButton
              key={step.kind}
              step={step}
              hotkey={n + 1}
              className={n === 0 ? "button button-primary" : "button"}
            >
              <kbd className="hotkey">{n + 1}</kbd>
              {shortLabel(step)}
            </StepButton>
          ))}
        </div>
      )}
    </div>
  );
}

/** Opens a step. A mixed set and a mock interview are made first, then opened. With `hotkey`,
 * pressing that number does the same, unless something is being typed. */
function StepButton({
  step,
  hotkey,
  className,
  children,
}: {
  step: Step;
  hotkey?: number;
  className: string;
  children: ReactNode;
}) {
  const navigate = useNavigate();
  const mix = useCreateMix(step.space_id);
  const mock = useStartMock(step.space_id);
  const pending = mix.isPending || mock.isPending;
  const to =
    step.kind === "coding"
      ? `/coding/${step.target_id}`
      : step.kind === "continue_mock"
        ? `/mock/${step.target_id}`
        : `/sets/${step.target_id}`;

  function run() {
    if (pending) return;
    if (startsMix(step)) {
      mix.mutate(MIX_QUESTIONS, { onSuccess: (set) => navigate(`/sets/${set.id}`) });
    } else if (step.kind === "mock") {
      mock.mutate(step.problem_id!, { onSuccess: (made) => navigate(`/mock/${made.id}`) });
    } else {
      navigate(to);
    }
  }

  useEffect(() => {
    if (hotkey === undefined) return;
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const typing = target?.closest?.("input, textarea, select, [contenteditable=true]");
      if (typing || event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.key === String(hotkey)) run();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const label = `${shortLabel(step)}: ${step.title}`;
  if (startsMix(step) || step.kind === "mock") {
    return (
      <>
        <button
          type="button"
          className={className}
          disabled={pending}
          onClick={run}
          aria-label={label}
        >
          {children}
        </button>
        <ErrorNote error={mix.error ?? mock.error} />
      </>
    );
  }
  return (
    <Link to={to} className={className} aria-label={label}>
      {children}
    </Link>
  );
}

// --- The cards beside Alfred -----------------------------------------------------------------

function StepCard({ step }: { step: Step }) {
  const interview = step.kind === "mock" || step.kind === "continue_mock";
  const action =
    step.kind === "coding"
      ? "Open editor"
      : step.kind === "mock"
        ? "Start interview"
        : step.kind === "continue_mock"
          ? "Resume interview"
          : step.kind === "round"
            ? "Open round"
            : "Start";
  const plain = !interview && step.kind !== "coding";
  return (
    <article className={`card hub-card step-card step-${interview ? "mock" : step.kind}`}>
      <div className="row">
        <span className="step-eyebrow">
          {KIND_LABELS[step.kind].toLowerCase()} · {costNote(step)}
        </span>
        {step.done_today && <Pill tone="good">Done today</Pill>}
      </div>
      <h2 className="step-title">{cardTitle(step)}</h2>
      {step.preview && (
        <pre className="code-peek" aria-label="The function to write">
          {step.preview}
          {"\n    ..."}
        </pre>
      )}
      <p className="step-reason">{step.reason}</p>
      <div>
        <StepButton
          step={step}
          className={`button button-small step-action${plain ? " button-primary" : ""}`}
        >
          {action}
        </StepButton>
      </div>
    </article>
  );
}

function ProgressCard({ tracks }: { tracks: TrackProgress[] }) {
  const radius = 70;
  const circumference = 2 * Math.PI * radius;
  const all = totals(tracks);
  return (
    <article className="card hub-card ring-card" aria-label="Questions right, by track">
      <div className="ring">
        <svg viewBox="0 0 170 170" aria-hidden="true">
          <circle cx="85" cy="85" r={radius} className="ring-track" />
          {ringArcs(tracks, circumference).map(
            (arc, n) =>
              arc.length > 0 && (
                <circle
                  key={n}
                  cx="85"
                  cy="85"
                  r={radius}
                  className="ring-arc"
                  stroke={arc.color}
                  strokeDasharray={`${arc.length} ${circumference}`}
                  strokeDashoffset={-arc.offset}
                  transform="rotate(-90 85 85)"
                />
              ),
          )}
        </svg>
        <div className="ring-center">
          <span className="ring-number">{all.right}</span>
          <span className="ring-label">of {all.questions} right</span>
        </div>
      </div>
      <ul className="legend">
        {tracks.map((track, n) => (
          <li key={track.id}>
            <span className="legend-dot" style={{ background: trackColor(n) }} aria-hidden="true" />
            <span className="legend-name">{track.name}</span>
            <span className="mono">{track.right}</span>
          </li>
        ))}
      </ul>
    </article>
  );
}

function ActivityCard({ today }: { today: Today }) {
  const all = totals(today.tracks);
  const bars = pulse(today.activity);
  const days = bars.filter((height) => height > 0).length;
  return (
    <article className="card hub-card activity-card">
      <div className="row">
        <h2 className="hub-card-title">Activity</h2>
        <span className="mono small muted">last {bars.length} days</span>
      </div>
      <div
        className="pulse"
        role="img"
        aria-label={`Practice on ${plural(days, "day")} of the last ${bars.length}`}
      >
        {bars.map((height, n) => (
          <span
            key={n}
            className={height > 0 ? "pulse-bar pulse-on" : "pulse-bar"}
            style={height > 0 ? { height: `${height * 100}%` } : undefined}
          />
        ))}
      </div>
      <ol className="week" aria-label="This week">
        {weekDays(today.activity).map((day, n) => (
          <li key={n} aria-current={day.today ? "date" : undefined}>
            <span className={day.practised ? "week-dot week-on" : "week-dot"} aria-hidden="true" />
            <span className="week-letter" aria-hidden="true">
              {day.letter}
            </span>
            <span className="visually-hidden">
              {day.today ? "Today" : day.letter}: {day.practised ? "practised" : "nothing"}
            </span>
          </li>
        ))}
      </ol>
      <div className="stats">
        <div>
          <div className={today.streak > 0 ? "stat-number good-text" : "stat-number"}>
            {today.streak}
          </div>
          <div className="stat-label">day streak</div>
        </div>
        <div>
          <div className="stat-number">{all.answered}</div>
          <div className="stat-label">answered</div>
        </div>
        <div>
          <div className="stat-number">
            {all.answered === 0 ? "–" : percent(all.right, all.answered)}
          </div>
          <div className="stat-label">right</div>
        </div>
      </div>
    </article>
  );
}

// --- Below the hub ---------------------------------------------------------------------------

function CoursesPanel() {
  const courses = useSpaces("course");
  return (
    <section className="card panel">
      <div className="row">
        <h2>Courses</h2>
        <Link to="/courses" className="small">
          All courses
        </Link>
      </div>
      {!courses.data ? (
        <Loading error={courses.error} />
      ) : courses.data.length === 0 ? (
        <p className="muted small">
          No courses yet. Create one to turn your slides and PDFs into practice questions.
        </p>
      ) : (
        <div className="panel-grid">
          {courses.data.slice(0, 4).map((course) => (
            <Link key={course.id} to={`/courses/${course.id}`} className="mini-card">
              <span className="mini-name">{course.name}</span>
              <span className="small muted">
                {plural(course.documents, "document")} · {plural(course.sets, "practice set")}
              </span>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

function PrepPanel({ tracks }: { tracks: TrackProgress[] }) {
  return (
    <section className="card panel">
      <div className="row">
        <h2>Interview prep</h2>
        <Link to="/drills" className="small">
          All tracks
        </Link>
      </div>
      <div className="prep-rows">
        {tracks.map((track, n) => (
          <Link key={track.id} to={`/drills/${track.id}`} className="prep-row">
            <span className="legend-dot" style={{ background: trackColor(n) }} aria-hidden="true" />
            <span className="prep-name">{track.name}</span>
            <span className="mono small muted">
              {track.right}/{track.questions}
              {track.due > 0 && ` · ${track.due} due`}
              {track.coding > 0 && ` · ${track.coding_solved}/${track.coding} coded`}
            </span>
          </Link>
        ))}
        <Link to="/interview" className="prep-row">
          <span className="legend-dot legend-dot-plain" aria-hidden="true" />
          <span className="prep-name">Full interview</span>
          <span className="mono small muted">timed · three parts</span>
        </Link>
        <Link to="/about-you" className="prep-row">
          <span className="legend-dot legend-dot-plain" aria-hidden="true" />
          <span className="prep-name">About you</span>
          <span className="mono small muted">your own work</span>
        </Link>
      </div>
    </section>
  );
}

function WeakSpots({ today }: { today: Today }) {
  return (
    <section className="card panel weak-spots">
      <h2>Weak spots</h2>
      {today.weak_spots.length === 0 ? (
        <p className="muted small">None yet. Topics show up here once you've missed questions.</p>
      ) : (
        <div className="chips">
          {today.weak_spots.map((spot) => (
            <Link
              key={`${spot.space_id}/${spot.topic}`}
              to={`/drills/${spot.space_id}`}
              className="weak-chip"
              title={spot.track}
            >
              {spot.topic}
              <span className="mono weak-score">{percent(spot.right, spot.answered)}</span>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}
