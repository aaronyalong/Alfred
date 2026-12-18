// The Today page's logic with no React in it, so it can be tested directly.
import type { Step, StepKind, TopicStrength, TrackProgress } from "./api/client";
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
};

export const ACTION_LABELS: Record<StepKind, string> = {
  mix: "Start",
  topic: "Start",
  coding: "Solve",
  mock: "Start",
  continue_mock: "Continue",
  round: "Open",
};

/** What a step costs: most are free; the ones Claude reads use API credit. */
export function costNote(step: Step): string {
  if (!step.uses_credit) return "free";
  return step.kind === "round"
    ? "API credit: under 1¢ an answer"
    : `API credit: ${MOCK_COST} an interview`;
}

/** What Alfred says above the plan. */
export function todayLine(steps: Step[]): string {
  if (steps.length === 0) return "There's nothing to practise yet.";
  const left = steps.filter((s) => !s.done_today);
  if (left.length === 0) {
    return "You've done every kind of practice on today's list. Anything more is a bonus.";
  }
  if (left.length < steps.length) {
    return `${steps.length - left.length} of ${steps.length} done today. Next: ${left[0]!.title}.`;
  }
  const free = steps.filter((s) => !s.uses_credit).length;
  const cost =
    free === steps.length ? "All free." : free === 0 ? "" : `${free} of them cost nothing.`;
  return `${plural(steps.length, "thing")} for today, picked from what you've practised so far. ${cost}`.trim();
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
  return missed > 0 ? `${base} · ${missed} to win back` : base;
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
  if (track.coding > 0) lines.push(`${track.coding_solved} of ${track.coding} problems solved`);
  if (track.mock_problems > 0) lines.push(`${plural(track.mocks_done, "mock interview")} done`);
  return lines;
}
