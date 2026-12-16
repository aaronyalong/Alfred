import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { MockDetail } from "../api/client";
import { serve } from "../test-api";
import { MockInterviewPage } from "./MockInterviewPage";

const interview: MockDetail = {
  id: "m1",
  problem_id: "url-shortener",
  title: "A URL shortener",
  status: "waiting",
  stage: "estimates",
  answers: 1,
  overall: null,
  created_at: "2026-12-16T10:00:00Z",
  space_id: "t1",
  space_name: "System design",
  error: null,
  cost_usd: 0.002,
  turns: [
    { role: "interviewer", stage: "requirements", text: "Let's design a URL shortener." },
    { role: "candidate", stage: "requirements", text: "How many links a month?" },
    { role: "interviewer", stage: "estimates", text: "100 million. What does that mean?" },
  ],
  scorecard: null,
};

function renderInterview() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/mock/m1"]}>
        <Routes>
          <Route path="/mock/:interviewId" element={<MockInterviewPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("the conversation shows each stage, and a reply is sent to the interviewer", async () => {
  const user = userEvent.setup();
  let sent: unknown;
  serve({
    "GET /api/mock-interviews/m1": () => interview,
    "POST /api/mock-interviews/m1/turns": async (request) => {
      sent = await request.json();
      return { ...interview, status: "thinking" };
    },
  });
  renderInterview();

  expect(await screen.findByText("Stage 2 of 7 · Estimates")).toBeInTheDocument();
  expect(screen.getByText("How many links a month?")).toBeInTheDocument();
  expect(screen.getByText("Estimates", { selector: ".stage-divider" })).toBeInTheDocument();

  await user.type(screen.getByLabelText("Your reply"), "About 40 writes a second.");
  await user.click(screen.getByRole("button", { name: "Send" }));

  expect(sent).toEqual({ text: "About 40 writes a second.", move_on: false });
  expect(await screen.findByText(/Thinking…/)).toBeInTheDocument();
});

test("moving on with nothing typed says so for the candidate", async () => {
  const user = userEvent.setup();
  let sent: unknown;
  serve({
    "GET /api/mock-interviews/m1": () => interview,
    "POST /api/mock-interviews/m1/turns": async (request) => {
      sent = await request.json();
      return { ...interview, status: "thinking" };
    },
  });
  renderInterview();

  await user.click(await screen.findByRole("button", { name: "Move on to the API" }));

  expect(sent).toEqual({ text: "I'd like to move on to the API.", move_on: true });
});

test("a failed reply can be tried again", async () => {
  const user = userEvent.setup();
  const failed: MockDetail = {
    ...interview,
    error: "The API is busy. Please try again.",
    turns: [...interview.turns, { role: "candidate", stage: "estimates", text: "40 a second." }],
  };
  const calls = serve({
    "GET /api/mock-interviews/m1": () => failed,
    "POST /api/mock-interviews/m1/retry": () => ({ ...failed, status: "thinking" }),
  });
  renderInterview();

  expect(await screen.findByText("The API is busy. Please try again.")).toBeInTheDocument();
  expect(screen.queryByLabelText("Your reply")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Try again" }));

  expect(calls).toContain("POST /api/mock-interviews/m1/retry");
});

test("a finished interview shows its scorecard, with the candidate's own words", async () => {
  serve({
    "GET /api/mock-interviews/m1": () => ({
      ...interview,
      status: "done",
      overall: "solid",
      scorecard: {
        overall: "solid",
        summary: "A careful start.",
        focus_next: ["Back-of-envelope numbers"],
        notes: [],
        stages: [
          {
            stage: "requirements",
            rating: "strong",
            went_well: [{ text: "Asked about scale first.", quote: "How many links a month?" }],
            to_improve: ["Ask about expiry."],
          },
          { stage: "api", rating: "not_reached", went_well: [], to_improve: [] },
        ],
      },
    }),
  });
  renderInterview();

  expect(await screen.findByText("Solid, with gaps")).toBeInTheDocument();
  expect(screen.getByText("Asked about scale first.")).toBeInTheDocument();
  expect(screen.getByText("Strong")).toBeInTheDocument();
  expect(screen.getByText("Not reached")).toBeInTheDocument();
  expect(screen.getByText("Back-of-envelope numbers")).toBeInTheDocument();
  expect(screen.queryByLabelText("Your reply")).not.toBeInTheDocument();
});
