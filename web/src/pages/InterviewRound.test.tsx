import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { InterviewQuestion, ResponseOut, SetDetail } from "../api/client";
import { serve } from "../test-api";
import { SetPage } from "./SetPage";

const source = {
  document_id: "d1",
  document_name: "Resume.pdf",
  unit: "page",
  page: 1,
  quote: "Led the back end of a 5-person team",
} as const;

const role: InterviewQuestion = {
  type: "interview",
  id: "q1",
  kind: "role",
  question: "What was yours on that team?",
  key_points: ["Led the back end", "Ingestion, tenancy and alerts"],
  source: { ...source },
  flagged: false,
  last_rating: null,
};

const decision: InterviewQuestion = {
  ...role,
  id: "q2",
  kind: "decision",
  question: "Why an append-only ledger?",
};

const round: SetDetail = {
  id: "s1",
  name: "Interview round 1",
  status: "ready",
  error: null,
  count: 2,
  format: "interview",
  questions: 2,
  last_score: null,
  answered: 0,
  origin: "generated",
  document_ids: [],
  created_at: "2026-12-15T10:00:00Z",
  space_id: "p1",
  space_kind: "personal",
  space_name: "About you",
  items: [role, decision],
};

const graded: ResponseOut = {
  id: "r1",
  question_id: "q1",
  text: "I built the back end.",
  follow_ups: [],
  depth: 0,
  status: "ready",
  error: null,
  created_at: "2026-12-15T10:05:00Z",
  feedback: {
    rating: "solid",
    covered: [true, false],
    went_well: ["You owned it."],
    to_improve: ["Name the parts: ingestion, tenancy, alerts."],
    stronger_answer: "I led the back end: ingestion, tenancy and the alert loop.",
    notes: [],
  },
};

// Most tests here are about one answer and its feedback: follow-ups are switched off, as the
// candidate can do, and the tests about them switch them back on.
beforeEach(() => localStorage.setItem("alfred.followUps", "off"));

function renderRound() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/sets/s1"]}>
        <Routes>
          <Route path="/sets/:setId" element={<SetPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("an answer is read by Alfred, who says what it covered and how to improve it", async () => {
  const user = userEvent.setup();
  let sent: unknown;
  serve({
    "GET /api/sets/s1": () => round,
    "POST /api/questions/q1/responses": async (request) => {
      sent = await request.json();
      return { ...graded, status: "queued", feedback: null };
    },
    "GET /api/responses/r1": () => graded,
  });
  renderRound();

  expect(await screen.findByText("What was yours on that team?")).toBeInTheDocument();
  expect(screen.getByText("Your role")).toBeInTheDocument();
  // The key points stay hidden until the answer is in.
  expect(screen.queryByText("Led the back end")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Get feedback" })).toBeDisabled();

  await user.type(screen.getByLabelText("Your answer"), "I built the back end.");
  expect(screen.getByText("5 words · say more: about a minute spoken")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Get feedback" }));

  expect(await screen.findByRole("status")).toHaveTextContent("Solid, with gaps");
  expect(sent).toEqual({ text: "I built the back end.", follow_ups: 0 });
  expect(screen.getByText("You covered 1 of 2 key points.")).toBeInTheDocument();
  const points = screen.getAllByRole("listitem").slice(0, 2);
  expect(within(points[0]!).getByRole("img", { name: "Covered" })).toBeInTheDocument();
  expect(within(points[1]!).getByRole("img", { name: "Missing" })).toBeInTheDocument();
  expect(screen.getByText("Name the parts: ingestion, tenancy, alerts.")).toBeInTheDocument();
  expect(
    screen.getByText("I led the back end: ingestion, tenancy and the alert loop."),
  ).toBeInTheDocument();
  expect(screen.getByText("Where I found it · Resume.pdf, page 1")).toBeInTheDocument();

  // The second question is skipped, and the round ends with a summary.
  await user.click(screen.getByRole("button", { name: "Next question" }));
  expect(screen.getByText("Why an append-only ledger?")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Skip this question" }));
  await user.click(screen.getByRole("button", { name: "Finish round" }));

  expect(
    screen.getByText("1 solid. Work on the gaps, then answer those questions again out loud."),
  ).toBeInTheDocument();
  expect(screen.getByText("Skipped")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Back to About you" })).toHaveAttribute(
    "href",
    "/about-you",
  );
});

test("when feedback fails, Alfred says why", async () => {
  const user = userEvent.setup();
  serve({
    "GET /api/sets/s1": () => round,
    "POST /api/questions/q1/responses": () => ({ ...graded, status: "queued", feedback: null }),
    "GET /api/responses/r1": () => ({
      ...graded,
      status: "failed",
      error: "Processing kept failing, so it was stopped. Please try again.",
      feedback: null,
    }),
  });
  renderRound();

  await user.type(await screen.findByLabelText("Your answer"), "An answer.");
  await user.click(screen.getByRole("button", { name: "Get feedback" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("Processing kept failing");
});

// After a reply the page polls again, two seconds later.
const NEXT_POLL = { timeout: 4000 };

const waiting: ResponseOut = { ...graded, depth: 2, status: "queued", feedback: null };
const asked: ResponseOut = {
  ...waiting,
  status: "asked",
  follow_ups: [{ question: "Which part was hardest to get right?", answer: null }],
};

test("Alfred asks a follow-up, and the feedback comes after the reply", async () => {
  const user = userEvent.setup();
  localStorage.removeItem("alfred.followUps"); // on, unless switched off
  const sent: unknown[] = [];
  let current = asked;
  serve({
    "GET /api/sets/s1": () => round,
    "POST /api/questions/q1/responses": async (request) => {
      sent.push(await request.json());
      return waiting;
    },
    "GET /api/responses/r1": () => current,
    "POST /api/responses/r1/replies": async (request) => {
      const body = (await request.json()) as { text: string };
      sent.push(body);
      // The reply is in, and by the next poll the feedback is written.
      const follow_ups = [{ question: asked.follow_ups[0]!.question, answer: body.text }];
      current = { ...graded, depth: 2, follow_ups };
      return { ...waiting, follow_ups };
    },
  });
  renderRound();

  await user.type(await screen.findByLabelText("Your answer"), "I built the back end.");
  await user.click(screen.getByRole("button", { name: "Answer" }));

  expect(await screen.findByText("Which part was hardest to get right?")).toBeInTheDocument();
  expect(screen.getByText("Follow-up 1")).toBeInTheDocument();
  expect(screen.getByText("I built the back end.")).toBeInTheDocument();
  // No feedback and no key points until the exchange is over.
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(screen.queryByText("Led the back end")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Next question" })).not.toBeInTheDocument();

  expect(screen.getByRole("button", { name: "Reply" })).toBeDisabled();
  await user.type(screen.getByLabelText("Your reply"), "The alert loop.");
  await user.click(screen.getByRole("button", { name: "Reply" }));

  expect(await screen.findByRole("status", {}, NEXT_POLL)).toHaveTextContent("Solid, with gaps");
  expect(sent).toEqual([
    { text: "I built the back end.", follow_ups: 2 },
    { text: "The alert loop." },
  ]);
  expect(screen.getByText("Your reply")).toBeInTheDocument();
  expect(screen.getByText("The alert loop.")).toBeInTheDocument();
  expect(screen.queryByLabelText("Your reply")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Next question" })).toBeInTheDocument();
}, 15_000);

test("a follow-up can be skipped for the feedback, and a failure tried again", async () => {
  const user = userEvent.setup();
  localStorage.removeItem("alfred.followUps");
  const calls: string[] = [];
  let current = asked;
  serve({
    "GET /api/sets/s1": () => round,
    "POST /api/questions/q1/responses": () => waiting,
    "GET /api/responses/r1": () => current,
    "POST /api/responses/r1/finish": () => {
      calls.push("finish");
      current = { ...waiting, depth: 0, status: "failed", error: "Claude is busy. Try again." };
      return { ...waiting, depth: 0 };
    },
    "POST /api/responses/r1/retry": () => {
      calls.push("retry");
      current = graded;
      return { ...waiting, depth: 0 };
    },
  });
  renderRound();

  await user.type(await screen.findByLabelText("Your answer"), "I built the back end.");
  await user.click(screen.getByRole("button", { name: "Answer" }));
  await user.click(await screen.findByRole("button", { name: "Skip to feedback" }));

  expect(await screen.findByRole("alert", {}, NEXT_POLL)).toHaveTextContent(
    "Claude is busy. Try again.",
  );
  // The follow-up that was skipped is gone from the exchange.
  expect(screen.queryByText("Which part was hardest to get right?")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Try again" }));

  expect(await screen.findByRole("status", {}, NEXT_POLL)).toHaveTextContent("Solid, with gaps");
  expect(calls).toEqual(["finish", "retry"]);
}, 15_000);

test("follow-ups can be switched off, and the choice is remembered", async () => {
  const user = userEvent.setup();
  localStorage.removeItem("alfred.followUps");
  serve({ "GET /api/sets/s1": () => round });
  renderRound();

  const box = await screen.findByRole("checkbox", { name: /Ask me follow-up questions first/ });
  expect(box).toBeChecked();
  expect(screen.getByRole("button", { name: "Answer" })).toBeInTheDocument();
  await user.click(box);
  expect(screen.getByRole("button", { name: "Get feedback" })).toBeInTheDocument();
  expect(localStorage.getItem("alfred.followUps")).toBe("off");

  // The next question starts with the same choice.
  await user.click(screen.getByRole("button", { name: "Skip this question" }));
  await user.click(screen.getByRole("button", { name: "Next question" }));
  expect(screen.getByRole("checkbox", { name: /Ask me follow-up/ })).not.toBeChecked();
});

test("a finished round can be retaken, and each question says how it went last time", async () => {
  const user = userEvent.setup();
  let fetches = 0;
  serve({
    // After the round, the set is fetched again: by then the first answer has its rating.
    "GET /api/sets/s1": () => {
      fetches += 1;
      if (fetches === 1) return round;
      return { ...round, answered: 1, items: [{ ...role, last_rating: "solid" }, decision] };
    },
    "POST /api/questions/q1/responses": () => ({ ...graded, status: "queued", feedback: null }),
    "GET /api/responses/r1": () => graded,
  });
  renderRound();

  // A first try says nothing about last time.
  await user.type(await screen.findByLabelText("Your answer"), "I built the back end.");
  expect(screen.queryByText(/Last time/)).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Get feedback" }));
  await screen.findByRole("status");
  await user.click(screen.getByRole("button", { name: "Next question" }));
  await user.click(screen.getByRole("button", { name: "Skip this question" }));
  await user.click(screen.getByRole("button", { name: "Finish round" }));

  await user.click(screen.getByRole("button", { name: "Retake this round" }));

  // Back at the first question, with an empty answer and last time's rating.
  expect(screen.getByText("Question 1 of 2")).toBeInTheDocument();
  expect(screen.getByLabelText("Your answer")).toHaveValue("");
  expect(await screen.findByText("Last time: solid, with gaps")).toBeInTheDocument();
});
