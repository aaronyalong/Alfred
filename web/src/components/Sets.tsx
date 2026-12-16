// A space's practice sets, newest last, each linking to its page.
import { Link } from "react-router-dom";

import type { SetSummary } from "../api/client";
import { FORMAT_LABELS, percent, plural } from "../quiz";
import { Pill } from "./Status";

export function SetList({ sets, empty }: { sets: SetSummary[]; empty: string }) {
  return (
    <div className="card list">
      {sets.length === 0 && <div className="empty">{empty}</div>}
      {sets.map((set) => (
        <SetRow key={set.id} set={set} />
      ))}
    </div>
  );
}

function SetRow({ set }: { set: SetSummary }) {
  const date = new Date(set.created_at).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
  const size = set.status === "ready" ? set.questions : set.count;
  return (
    <Link to={`/sets/${set.id}`} className="list-row">
      <div className="list-main">
        <span className="list-title">{set.name}</span>
        <span className="small muted mono">
          {plural(size, "question")} · {FORMAT_LABELS[set.format]} · {date}
        </span>
        {set.error && <span className="small error">{set.error}</span>}
      </div>
      <div className="list-side">
        <SetStatus set={set} />
      </div>
    </Link>
  );
}

function SetStatus({ set }: { set: SetSummary }) {
  switch (set.status) {
    case "failed":
      return <Pill tone="bad">Failed</Pill>;
    case "queued":
      return <Pill tone="wait">Queued</Pill>;
    case "generating":
      return <Pill tone="wait">Writing questions…</Pill>;
    case "ready":
      if (set.format === "interview")
        return set.answered === 0 ? (
          <span className="muted small">Not taken yet</span>
        ) : (
          <span className="muted small">
            {set.answered} of {set.questions} answered
          </span>
        );
      return set.last_score ? (
        <strong>{percent(set.last_score.correct, set.last_score.total)}</strong>
      ) : (
        <span className="muted small">Not taken yet</span>
      );
  }
}
