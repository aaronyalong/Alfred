// Interview round logic with no React in it, so it can be tested directly.
import type { InterviewKind, Rating } from "./api/client";
import { plural } from "./quiz";

export const KIND_LABELS: Record<InterviewKind, string> = {
  walkthrough: "Walkthrough",
  decision: "Design decision",
  tradeoff: "Trade-off",
  numbers: "Your numbers",
  role: "Your role",
  behavioral: "Behavioral",
};

export const RATING_LABELS: Record<Rating, string> = {
  strong: "Strong answer",
  solid: "Solid, with gaps",
  needs_work: "Needs work",
};

/** How a question went the last time it was answered, shown before a retake. */
export const LAST_TIME: Record<Rating, string> = {
  strong: "Last time: strong",
  solid: "Last time: solid, with gaps",
  needs_work: "Last time: needs work",
};

/** Questions in one interview round. */
export const ROUND_QUESTIONS = 5;

/** Follow-up questions Alfred may ask after an answer, when they're switched on. */
export const FOLLOW_UPS = 2;

const FOLLOW_UPS_KEY = "alfred.followUps";

/** Whether Alfred asks follow-ups: on until switched off, and remembered in this browser. */
export function followUpsOn(): boolean {
  return localStorage.getItem(FOLLOW_UPS_KEY) !== "off";
}

export function rememberFollowUps(on: boolean): void {
  localStorage.setItem(FOLLOW_UPS_KEY, on ? "on" : "off");
}

/** About a minute spoken, which is what most interview answers should take. */
export const SPOKEN_MINUTE = { low: 120, high: 180 };

export function wordCount(text: string): number {
  return text.split(/\s+/).filter(Boolean).length;
}

/** How long an answer is, against about a minute spoken. */
export function lengthNote(text: string): string {
  const words = wordCount(text);
  const counted = plural(words, "word");
  if (words < SPOKEN_MINUTE.low / 2) return `${counted} · say more: about a minute spoken`;
  if (words > SPOKEN_MINUTE.high * 1.5)
    return `${counted} · long: interviewers drift after two minutes`;
  return `${counted} · about a minute spoken`;
}

/** How long a reply to a follow-up is: those are shorter, so only a long one is remarked on. */
export function replyNote(text: string): string {
  const words = wordCount(text);
  const counted = plural(words, "word");
  return words > SPOKEN_MINUTE.high ? `${counted} · long for a follow-up` : counted;
}

/** The progress segment of a question: by its rating once answered. */
export function segmentClass(rating: Rating | "skipped" | undefined, current: boolean): string {
  if (rating === "strong") return "segment right";
  if (rating === "solid") return "segment solid";
  if (rating === "needs_work") return "segment wrong";
  if (rating === "skipped") return "segment skipped";
  return current ? "segment current" : "segment";
}

/** What Alfred says at the end of a round. */
export function roundRemark(ratings: (Rating | "skipped")[]): string {
  const count = (r: Rating | "skipped") => ratings.filter((x) => x === r).length;
  const answered = ratings.length - count("skipped");
  if (answered === 0)
    return "You skipped every question. Try one out loud next time: it's the practice that counts.";
  const parts = [
    count("strong") && `${count("strong")} strong`,
    count("solid") && `${count("solid")} solid`,
    count("needs_work") && `${count("needs_work")} to work on`,
  ].filter(Boolean);
  if (count("strong") === answered)
    return `All ${plural(answered, "answer")} strong. Try a new round to go deeper.`;
  return `${parts.join(", ")}. Work on the gaps, then answer those questions again out loud.`;
}
