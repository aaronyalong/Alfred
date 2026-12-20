// The bar under the header while a full interview is under way: which part, its clock, and
// the way on to the next part. The parts themselves happen on their usual pages.
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { useFullInterviews, useNextPart } from "../api/hooks";
import { clock, currentPart, partPath, secondsLeft, spokenClock } from "../full";
import { ErrorNote } from "./Status";

export function SessionBar() {
  const interviews = useFullInterviews();
  const next = useNextPart();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [now, setNow] = useState(() => new Date());
  const report = interviews.data?.find((r) => r.status === "under_way");
  const current = report ? currentPart(report) : null;

  const startedAt = current?.part.started_at;

  useEffect(() => {
    if (!startedAt) return;
    setNow(new Date());
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, [startedAt]);

  if (!report || !current) return null;
  const { part, number } = current;
  const left = secondsLeft(part, now);
  const path = partPath(part);
  const last = number === report.parts.length;

  function finish() {
    if (next.isPending || !report) return;
    next.mutate(report.id, {
      onSuccess: (after) => {
        const then = currentPart(after);
        const to = then ? partPath(then.part) : null;
        navigate(to ?? `/interview/${after.id}`);
      },
    });
  }

  return (
    <aside className="session-bar" aria-label="Full interview">
      <div className="session-inner">
        <div className="session-part">
          <span className="eyebrow">
            Full interview · part {number} of {report.parts.length}
          </span>
          <span className="session-title">
            {part.label}: {part.title}
          </span>
        </div>
        <div className={left < 0 ? "session-clock over" : "session-clock"}>
          <span aria-hidden="true">{clock(left)}</span>
          {/* Read out when the minute changes, not every second. */}
          <span className="visually-hidden" role="timer" aria-live="polite">
            {spokenClock(left)}
          </span>
        </div>
        <div className="actions">
          {path && pathname !== path && (
            <Link to={path} className="button button-small">
              Back to this part
            </Link>
          )}
          <button
            type="button"
            className="button button-primary button-small"
            disabled={next.isPending}
            onClick={finish}
          >
            {last ? "Finish the interview" : "Finish this part"}
          </button>
        </div>
      </div>
      {next.error && (
        <div className="session-inner">
          <ErrorNote error={next.error} />
        </div>
      )}
    </aside>
  );
}
