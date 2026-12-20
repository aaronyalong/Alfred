// The home page's logic (today's plan and progress) with no React in it, so it can be tested directly.
import type { Step, StepKind, TopicStrength, TrackProgress } from "./api/client";
import { greeting } from "./alfred";
import { MOCK_COST } from "./mock";
import { plural } from "./quiz";

/** When the user's day began: their local midnight, for "done today". */
export function dayStart(now = new Date()): string {
  return new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString();
}

export const KIND_LABELS: Record<StepKind, string> = {
  mix: "Questions",
  topic: "Questions",
  coding: "Coding",
  mock: "Mock interview",
  continue_mock: "Mock interview",
  round: "About you",
  course: "Course",
};

/** What a step costs: most are free; the ones Claude reads use API credit. */
export function costNote(step: Step): string {
  if (!step.uses_credit) return "free";
  return step.kind === "round"
    ? "API credit: under 1¢ an answer"
    : `API credit: ${MOCK_COST} an interview`;
}

/** The big line in Alfred's bubble: a greeting, and where today stands. */
export function headline(steps: Step[], hour: number): string {
  const hello = greeting(hour);
  if (steps.length === 0) return `${hello}.`;
  const left = steps.filter((s) => !s.done_today).length;
  if (left === 0) return `${hello}. That's today done.`;
  if (left < steps.length) return `${hello}. ${steps.length - left} down, ${left} to go.`;
  return `${hello}. Ready for today's practice?`;
}

/** What Alfred says under it: the step to start with (shown highlighted) and why. */
export function startLine(steps: Step[]): { lead: string; focus: string; rest: string } {
  const plain = (lead: string) => ({ lead, focus: "", rest: "" });
  if (steps.length === 0) return plain("There's nothing to practise yet.");
  const left = steps.filter((s) => !s.done_today);
  const [first, next] = left;
  if (!first) {
    return plain("You've done every kind of practice on today's list. Anything more is a bonus.");
  }
  return {
    lead: left.length < steps.length ? "Next up: " : "First up: ",
    focus: first.title,
    rest: `. ${first.reason}${next ? ` Then: ${next.title}.` : ""}`,
  };
}

/** A step as a button under the bubble. */
export function shortLabel(step: Step): string {
  switch (step.kind) {
    case "mix":
      return step.title.startsWith("A refresher") ? "Start the refresher" : "Start the mixed set";
    case "topic":
      return `Start ${step.title.split(": ").slice(1).join(": ") || "the topic"}`;
    case "coding":
      return "Open the coding problem";
    case "mock":
      return "Start the mock interview";
    case "continue_mock":
      return "Resume the interview";
    case "round":
      return "Open your round";
    case "course":
      return "Review the course";
  }
}

/** Steps that start by making a mixed set in the step's space. */
export function startsMix(step: Step): boolean {
  return step.kind === "mix" || step.kind === "course";
}

/** A step's title on its card: the part after "A mock interview: ", where there is one. */
export function cardTitle(step: Step): string {
  const [, ...rest] = step.title.split(": ");
  return step.kind === "mix" || rest.length === 0 ? step.title : rest.join(": ");
}

/** The cards beside Alfred: every step but the questions, which the bubble is about. With
 * fewer than two, the questions get a card too, so the side isn't bare. */
export function sideSteps(steps: Step[]): Step[] {
  const others = steps.filter((s) => !["mix", "topic", "course"].includes(s.kind));
  return others.length >= 2 ? others : steps;
}

// --- Progress ring, activity --------------------------------------------------------------------

export const TRACK_COLORS = ["var(--brand)", "var(--lilac)", "var(--wait)", "#7cc7ff", "#ff8c5a"];

export function trackColor(index: number): string {
  return TRACK_COLORS[index % TRACK_COLORS.length]!;
}

/** The ring's arcs: each track's questions answered right, as a share of all questions. */
export function ringArcs(tracks: TrackProgress[], circumference: number) {
  const total = tracks.reduce((sum, t) => sum + t.questions, 0);
  let offset = 0;
  return tracks.map((track, n) => {
    const length = total === 0 ? 0 : (track.right / total) * circumference;
    const arc = { color: trackColor(n), length, offset };
    offset += length;
    return arc;
  });
}

export function totals(tracks: TrackProgress[]) {
  const sum = (pick: (t: TrackProgress) => number) => tracks.reduce((n, t) => n + pick(t), 0);
  return {
    questions: sum((t) => t.questions),
    answered: sum((t) => t.answered),
    right: sum((t) => t.right),
  };
}

export const PULSE_DAYS = 30;

/** The last 30 days as bar heights from 0 to 1: a day with no practice is 0, the busiest is 1. */
export function pulse(activity: number[]): number[] {
  const days = activity.slice(-PULSE_DAYS);
  const most = Math.max(1, ...days);
  return days.map((count) => (count === 0 ? 0 : 0.3 + 0.7 * (count / most)));
}

/** The last seven days, oldest first: each one's letter, whether it had practice, and today. */
export function weekDays(activity: number[], now = new Date()) {
  return activity.slice(-7).map((count, n, days) => {
    const ago = days.length - 1 - n;
    const date = new Date(now.getFullYear(), now.getMonth(), now.getDate() - ago);
    return { letter: "SMTWTFS"[date.getDay()]!, practised: count > 0, today: ago === 0 };
  });
}

/** A bar's two filled parts, as percentages: right, then answered but wrong. */
export function shares(right: number, answered: number, total: number) {
  if (total === 0) return { right: 0, wrong: 0 };
  return { right: (right / total) * 100, wrong: ((answered - right) / total) * 100 };
}

/** A topic's standing in words, or nothing before its first answer. */
export function describeStrength(strength: TopicStrength | undefined): string | null {
  if (!strength || strength.answered === 0) return null;
  const missed = strength.answered - strength.right;
  const base = `${strength.right} of ${strength.questions} right`;
  // Missed questions are due too, so only the right ones that came back are added.
  const back = strength.due - missed;
  const parts = [base];
  if (missed > 0) parts.push(`${missed} to win back`);
  if (back > 0) parts.push(`${back} due again`);
  return parts.join(" · ");
}

/** How many questions are waiting, for a mixed set's line: "6 due · " or nothing. */
export function dueNote(due: number): string {
  return due > 0 ? `${due} due · ` : "";
}

/** A track's card on the interview prep page: what it holds. */
export function describeTrack(track: TrackProgress): string {
  const parts = [plural(track.topics, "topic")];
  if (track.coding > 0) parts.push(plural(track.coding, "coding problem"));
  if (track.mock_problems > 0) parts.push(plural(track.mock_problems, "mock interview"));
  return parts.join(" · ");
}

/** A track's progress, one line per kind of practice it has. */
export function progressLines(track: TrackProgress): string[] {
  const lines = [`${track.right} of ${track.questions} questions right`];
  if (track.due > 0) lines.push(`${plural(track.due, "question")} due for review`);
  if (track.coding > 0) lines.push(`${track.coding_solved} of ${track.coding} problems solved`);
  if (track.mock_problems > 0) lines.push(`${plural(track.mocks_done, "mock interview")} done`);
  return lines;
}
