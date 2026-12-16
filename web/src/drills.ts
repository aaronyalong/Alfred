// Drill track logic with no React in it, so it can be tested directly.
import type { DocumentOut, SetSummary, SpaceDetail } from "./api/client";
import { percent, plural } from "./quiz";

/** Where a drill's questions come from: the built-in bank, or Claude writing new ones. */
export type QuestionSource = "bank" | "claude";

/** Questions Claude writes per click, and what that costs: $0.075 for 10 from the RAG notes
 * on Opus (2026-12-15). */
export const NEW_QUESTIONS = 10;
export const NEW_SET_COST = "about 8¢";
/** Questions in a mixed set: picked from every topic's bank and Claude's sets. */
export const MIX_QUESTIONS = 10;

export interface TopicRow {
  notes: DocumentOut;
  bank: SetSummary | undefined;
  written: SetSummary[]; // sets Claude wrote from these notes, newest last
}

/** A track's topics, in order: each topic's notes with its bank and Claude's sets. */
export function topicRows(track: SpaceDetail): TopicRow[] {
  return track.documents.map((notes) => {
    const from = track.sets.filter((s) => s.document_ids.includes(notes.id));
    return {
      notes,
      bank: from.find((s) => s.origin === "bank"),
      written: from.filter((s) => s.origin === "generated"),
    };
  });
}

/** A topic's practice so far, for its row. */
export function describeTopic(row: TopicRow): string {
  const parts = [plural(row.notes.pages ?? 0, "section")];
  if (row.bank) {
    parts.push(`${plural(row.bank.questions, "question")} in the bank`);
    const last = row.bank.last_score;
    parts.push(last ? `last ${percent(last.correct, last.total)}` : "not taken yet");
  }
  if (row.written.length > 0) parts.push(`${plural(row.written.length, "set")} from Claude`);
  return parts.join(" · ");
}

/** What Alfred says at the top of a track, for the chosen question source. */
export function trackLine(track: SpaceDetail, source: QuestionSource): string {
  if (source === "claude") {
    return `I'll write ${NEW_QUESTIONS} new questions from a topic's notes, on what you haven't been asked yet, each checked against them. That uses your API credit: ${NEW_SET_COST} a set.`;
  }
  const rows = topicRows(track);
  const fresh = rows.find((r) => r.bank && !r.bank.last_score);
  if (fresh) {
    return `Every bank question was written and checked ahead of time, so practice is free. Start with ${fresh.notes.name}?`;
  }
  return "You've been through every topic's bank. A mixed set brings back what you missed, then the rest, a little from each topic.";
}

/** A track's mixed sets, oldest first. */
export function mixedSets(track: SpaceDetail): SetSummary[] {
  return track.sets.filter((s) => s.origin === "mix");
}
