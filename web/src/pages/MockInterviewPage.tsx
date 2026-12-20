import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { MockDetail, MockTurn, Scorecard } from "../api/client";
import { useMockAction, useMockInterview } from "../api/hooks";
import { AlfredSays } from "../components/Alfred";
import { SpinnerIcon } from "../components/icons";
import { ErrorNote, Loading, Pill } from "../components/Status";
import { RATING_LABELS } from "../interview";
import {
  STAGES,
  STAGE_RATING_LABELS,
  isBusy,
  moveOnText,
  nextStage,
  replyFailed,
  stageClass,
  stageLabel,
  stageNumber,
  stagePhrase,
} from "../mock";
import { spacePath } from "../paths";
import { useTitle } from "../title";

/** A mock design interview: a chat with Alfred as the interviewer, then a scorecard. */
export function MockInterviewPage() {
  const { interviewId = "" } = useParams();
  const interview = useMockInterview(interviewId);
  useTitle(interview.data && `Mock interview: ${interview.data.title}`);
  if (!interview.data) return <Loading error={interview.error} />;
  const data = interview.data;

  return (
    <div className="reading stack">
      <div className="quiz-top">
        <nav aria-label="Breadcrumb" className="breadcrumb">
          <Link to="/drills">Interview prep</Link> /{" "}
          <Link to={spacePath("drills", data.space_id)}>{data.space_name}</Link> / Mock interview
        </nav>
        <h1>{data.title}</h1>
        <div className="row small muted mono">
          <span>
            Stage {stageNumber(data.stage)} of {STAGES.length} · {stageLabel(data.stage)}
          </span>
          <span>{data.status === "done" ? "Finished" : "In progress"}</span>
        </div>
        <div className="segments" aria-hidden="true">
          {STAGES.map((s) => (
            <span key={s.id} className={stageClass(s.id, data.stage)} title={s.label} />
          ))}
        </div>
      </div>

      {data.scorecard && <ScorecardView card={data.scorecard} />}
      {data.scorecard && <h2>Transcript</h2>}
      <Transcript turns={data.turns} />
      {data.status !== "done" && <Composer interview={data} />}
    </div>
  );
}

function Transcript({ turns }: { turns: MockTurn[] }) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => end.current?.scrollIntoView?.({ block: "end" }), [turns.length]);
  return (
    <div className="chat" aria-live="polite">
      {turns.map((turn, i) => (
        <div key={i} className="stack-tight">
          {i > 0 && turn.stage !== turns[i - 1]!.stage && (
            <p className="stage-divider eyebrow">{stageLabel(turn.stage)}</p>
          )}
          {turn.role === "interviewer" ? (
            <AlfredSays>
              <p className="alfred-line turn-text">{turn.text}</p>
            </AlfredSays>
          ) : (
            <p className="turn-text candidate-turn">
              <span className="visually-hidden">You: </span>
              {turn.text}
            </p>
          )}
        </div>
      ))}
      <div ref={end} />
    </div>
  );
}

function Composer({ interview }: { interview: MockDetail }) {
  const [text, setText] = useState("");
  const action = useMockAction(interview.id);
  const next = nextStage(interview.stage);

  function send(moveOn: boolean) {
    const message = text.trim() || (moveOn ? moveOnText(interview.stage) : "");
    if (!message) return;
    action.mutate({ kind: "say", text: message, moveOn }, { onSuccess: () => setText("") });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(false);
  }

  if (isBusy(interview)) {
    return (
      <AlfredSays>
        <p className="alfred-line thinking" role="status">
          <SpinnerIcon /> {interview.status === "scoring" ? "Writing your scorecard…" : "Thinking…"}
        </p>
      </AlfredSays>
    );
  }

  if (replyFailed(interview)) {
    return (
      <div className="stack-tight">
        <p className="error" role="alert">
          {interview.error ?? "The reply didn't come through."}
        </p>
        <div className="actions">
          <button
            type="button"
            className="button button-primary"
            disabled={action.isPending}
            onClick={() => action.mutate({ kind: "retry" })}
          >
            Try again
          </button>
        </div>
        <ErrorNote error={action.error} />
      </div>
    );
  }

  const answered = interview.answers > 0;
  return (
    <form className="stack-tight" onSubmit={submit}>
      {interview.error && (
        <p className="error" role="alert">
          {interview.error}
        </p>
      )}
      <label htmlFor="reply" className="visually-hidden">
        Your reply
      </label>
      <textarea
        id="reply"
        className="text-input reply-input"
        placeholder="Think out loud: say what you would do, and why."
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) send(false);
        }}
      />
      <div className="row">
        <button
          type="button"
          className="link-button quiet"
          disabled={!answered || action.isPending}
          onClick={() => action.mutate({ kind: "finish" })}
        >
          End and get feedback
        </button>
        <div className="actions">
          <button
            type="button"
            className="button"
            disabled={action.isPending}
            onClick={() => send(true)}
          >
            {next ? `Move on to ${stagePhrase(next)}` : "Wrap up"}
          </button>
          <button
            type="submit"
            className="button button-primary"
            disabled={!text.trim() || action.isPending}
          >
            Send
          </button>
        </div>
      </div>
      <ErrorNote error={action.error} />
    </form>
  );
}

function ScorecardView({ card }: { card: Scorecard }) {
  return (
    <div className="card card-pad stack score-card">
      <div>
        <span className="eyebrow">scorecard</span>
        <AlfredSays>
          <p role="status" className={`verdict rating-${card.overall}`}>
            {RATING_LABELS[card.overall]}
          </p>
          <p className="alfred-line">{card.summary}</p>
        </AlfredSays>
      </div>

      {card.focus_next.length > 0 && (
        <section className="stack-tight">
          <span className="eyebrow">Practice next</span>
          <ol className="notes">
            {card.focus_next.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ol>
        </section>
      )}

      <div className="list">
        {card.stages.map((stage) => (
          <section key={stage.stage} className="stage-score stack-tight">
            <div className="row">
              <h2>{stageLabel(stage.stage)}</h2>
              <StagePill rating={stage.rating} />
            </div>
            {stage.went_well.length > 0 && (
              <ul className="notes">
                {stage.went_well.map((point) => (
                  <li key={point.text}>
                    {point.text} <q className="muted">{point.quote}</q>
                  </li>
                ))}
              </ul>
            )}
            {stage.to_improve.length > 0 && (
              <ul className="notes improve">
                {stage.to_improve.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>
      {card.notes.map((note) => (
        <p key={note} className="small caution">
          {note}
        </p>
      ))}
    </div>
  );
}

function StagePill({ rating }: { rating: Scorecard["stages"][number]["rating"] }) {
  const label = STAGE_RATING_LABELS[rating];
  switch (rating) {
    case "strong":
      return <Pill tone="good">{label}</Pill>;
    case "solid":
      return <Pill tone="wait">{label}</Pill>;
    case "needs_work":
      return <Pill tone="bad">{label}</Pill>;
    case "not_reached":
      return <span className="muted small">{label}</span>;
  }
}
