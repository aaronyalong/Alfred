// The typed API client. `schema.d.ts` is generated from the backend (`npm run api:types`),
// so a change to the API that the frontend doesn't follow fails the type check.
import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

type Schemas = components["schemas"];
export type SpaceKind = Schemas["SpaceKind"];
export type SpaceSummary = Schemas["SpaceSummary"];
export type SpaceDetail = Schemas["SpaceDetail"];
export type DocumentOut = Schemas["DocumentOut"];
export type ImportIn = Schemas["ImportIn"];
export type ImportOut = Schemas["ImportOut"];
export type DocumentPages = Schemas["DocumentPages"];
export type SetSummary = Schemas["SetSummary"];
export type SetDetail = Schemas["SetDetail"];
export type SetIn = Schemas["SetIn"];
export type SetFormat = Schemas["SetFormat"];
export type AnyQuestion = SetDetail["items"][number];
/** A quiz question: multiple choice or true/false, with an answer key. */
export type Question = Exclude<AnyQuestion, { type: "interview" }>;
/** An open question about the candidate's own work, answered in their own words. */
export type InterviewQuestion = Extract<AnyQuestion, { type: "interview" }>;
export type InterviewKind = InterviewQuestion["kind"];
export type ResponseOut = Schemas["ResponseOut"];
export type FeedbackOut = Schemas["FeedbackOut"];
export type Rating = Schemas["Rating"];
export type Source = Schemas["SourceOut"];
export type Bloom = Schemas["Bloom"];
export type AttemptOut = Schemas["AttemptOut"];
export type Given = number | boolean;
export type ProblemOut = Schemas["ProblemOut"];
export type MockSummary = Schemas["MockSummary"];
export type MockDetail = Schemas["MockDetail"];
export type MockTurn = Schemas["MockTurnOut"];
export type Stage = Schemas["Stage"];
export type StageRating = Schemas["StageRating"];
export type Scorecard = Schemas["Scorecard"];
export type CodingSummary = Schemas["CodingSummary"];
export type CodingDetail = Schemas["CodingDetail"];
export type Case = Schemas["Case"];
export type Outcome = Schemas["Outcome"];
export type SubmissionIn = Schemas["SubmissionIn"];
export type SubmissionOut = Schemas["SubmissionOut"];
export type Today = Schemas["Today"];
export type Step = Schemas["Step"];
export type StepKind = Schemas["StepKind"];
export type TrackProgress = Schemas["TrackProgress"];
export type TopicStrength = Schemas["TopicStrength"];
export type ReviewCounts = Schemas["ReviewCounts"];
export type CodeReview = Schemas["CodeReview"];
export type HelpStatus = Schemas["HelpStatus"];
export type AskOut = Schemas["AskOut"];
export type FullReport = Schemas["Report"];
export type PartResult = Schemas["PartResult"];
export type PartKind = Schemas["PartKind"];

// The API is served from the same origin as the page (the dev server forwards /api to it).
export const api = createClient<paths>({
  baseUrl: window.location.origin,
  // Looked up on each call, not once at startup, so tests can replace `fetch`.
  fetch: (request) => globalThis.fetch(request),
});

/** A failed request, with a message that can be shown to the user as it is. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

interface Result<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** The response's data, or an ApiError carrying the server's explanation. */
export function unwrap<T>({ data, error, response }: Result<T>): T {
  if (response.ok) return data as T;
  throw new ApiError(errorMessage(error, response.status), response.status);
}

/** FastAPI puts a message in `detail`; for invalid input it is a list of problems. */
export function errorMessage(error: unknown, status: number): string {
  if (typeof error === "string" && error.trim()) return error;
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((d: { msg?: string }) => d.msg).filter(Boolean);
    if (messages.length) return messages.join("; ");
  }
  return status === 404 ? "Not found." : "Something went wrong. Please try again.";
}
