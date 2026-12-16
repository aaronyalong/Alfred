// Mock interview logic with no React in it, so it can be tested directly.
import type { MockDetail, MockSummary, Stage, StageRating } from "./api/client";
import { RATING_LABELS } from "./interview";
import { plural } from "./quiz";

/** Each stage's label, and how it reads in a sentence ("move on to the API"). */
export const STAGES: { id: Stage; label: string; phrase: string }[] = [
  { id: "requirements", label: "Requirements", phrase: "requirements" },
  { id: "estimates", label: "Estimates", phrase: "estimates" },
  { id: "api", label: "API", phrase: "the API" },
  { id: "data_model", label: "Data model", phrase: "the data model" },
  { id: "high_level", label: "High-level design", phrase: "the high-level design" },
  { id: "deep_dives", label: "Deep dives", phrase: "deep dives" },
  { id: "tradeoffs", label: "Trade-offs", phrase: "trade-offs" },
];

/** What one interview costs on Haiku: about 20 short replies and a scorecard. */
export const MOCK_COST = "about 2¢";

export const STAGE_RATING_LABELS: Record<StageRating, string> = {
  strong: "Strong",
  solid: "Solid",
  needs_work: "Needs work",
  not_reached: "Not reached",
};

export function stageLabel(stage: Stage): string {
  return STAGES.find((s) => s.id === stage)?.label ?? stage;
}

export function stagePhrase(stage: Stage): string {
  return STAGES.find((s) => s.id === stage)?.phrase ?? stage;
}

export function stageNumber(stage: Stage): number {
  return STAGES.findIndex((s) => s.id === stage) + 1;
}

/** The stage after this one, or null at the last. */
export function nextStage(stage: Stage): Stage | null {
  return STAGES[stageNumber(stage)]?.id ?? null;
}

/** The progress segment of a stage: done, current or still to come. */
export function stageClass(stage: Stage, current: Stage): string {
  const [n, at] = [stageNumber(stage), stageNumber(current)];
  if (n < at) return "segment right";
  return n === at ? "segment current" : "segment";
}

export function isBusy(interview: MockDetail): boolean {
  return interview.status === "thinking" || interview.status === "scoring";
}

/** The candidate's message is the last one: its reply failed, and can be asked for again. */
export function replyFailed(interview: MockDetail): boolean {
  return interview.status === "waiting" && interview.turns.at(-1)?.role === "candidate";
}

/** What the candidate sends when they ask to move on without writing anything. */
export function moveOnText(stage: Stage): string {
  const next = nextStage(stage);
  return next
    ? `I'd like to move on to ${stagePhrase(next)}.`
    : "I think that covers it. Let's wrap up.";
}

/** An interview in the track's list: its rating once scored, or how far it got. */
export function describeMock(interview: MockSummary): string {
  const answers = plural(interview.answers, "answer");
  if (interview.overall) return `${RATING_LABELS[interview.overall]} · ${answers}`;
  const at = `Stage ${stageNumber(interview.stage)} of ${STAGES.length}`;
  return `${at} · ${stageLabel(interview.stage)} · ${answers}`;
}
