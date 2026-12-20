// Full interview logic with no React in it, so it can be tested directly.
import type { FullReport, PartKind, PartResult, Rating } from "./api/client";
import { plural } from "./quiz";

export const PART_RATING_LABELS: Record<Rating, string> = {
  strong: "Strong",
  solid: "Solid",
  needs_work: "Needs work",
};

/** What each part is, for the page that starts an interview. */
export const PART_NOTES: Record<PartKind, string> = {
  coding: "One problem in the browser editor, run against hidden tests. Free.",
  design: "A system design interview with Alfred as the interviewer, then a scorecard.",
  behavioral: "Your latest About you round: questions about your own work, with follow-ups.",
};

/** What a full interview costs: the design interview and a round of answers, both on Haiku. */
export const FULL_COST = "about 2¢";

/** The page a part is done on. A design part has none until its clock starts. */
export function partPath(part: PartResult): string | null {
  if (!part.target_id) return null;
  switch (part.kind) {
    case "coding":
      return `/coding/${part.target_id}`;
    case "design":
      return `/mock/${part.target_id}`;
    case "behavioral":
      return `/sets/${part.target_id}`;
  }
}

/** The part under way, with its number. */
export function currentPart(report: FullReport): { part: PartResult; number: number } | null {
  if (report.current === null || report.current === undefined) return null;
  const part = report.parts[report.current];
  return part ? { part, number: report.current + 1 } : null;
}

/** Seconds left on a part's clock: negative once it has run over. */
export function secondsLeft(part: PartResult, now: Date): number {
  if (!part.started_at) return part.minutes * 60;
  const elapsed = (now.getTime() - new Date(part.started_at).getTime()) / 1000;
  return Math.round(part.minutes * 60 - elapsed);
}

/** "18:05" left, or "2:10 over". */
export function clock(seconds: number): string {
  const whole = Math.abs(seconds);
  const text = `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
  return seconds < 0 ? `${text} over` : text;
}

/** The clock for a screen reader, which is told only when the minute changes. */
export function spokenClock(seconds: number): string {
  const minutes = Math.floor(Math.abs(seconds) / 60);
  if (seconds < 0) return minutes === 0 ? "Time is up" : `${plural(minutes, "minute")} over`;
  return minutes === 0 ? "Under a minute left" : `${plural(minutes, "minute")} left`;
}

export function totalMinutes(parts: PartResult[]): number {
  return parts.reduce((sum, part) => sum + part.minutes, 0);
}

/** A part's state in the report. */
export function partState(part: PartResult): "not_reached" | "under_way" | "done" {
  if (!part.started_at) return "not_reached";
  return part.ended_at ? "done" : "under_way";
}

/** One line for an interview in the list of past ones. */
export function describeInterview(report: FullReport): string {
  const date = new Date(report.created_at).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
  if (report.status === "under_way") return `${date} · under way`;
  const rated = report.parts
    .filter((part) => part.rating)
    .map((part) => `${part.label}: ${PART_RATING_LABELS[part.rating!].toLowerCase()}`);
  return rated.length ? `${date} · ${rated.join(" · ")}` : `${date} · nothing rated`;
}
