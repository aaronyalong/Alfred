import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { Step, Today } from "../api/client";
import { serve } from "../test-api";
import { TodayPage } from "./TodayPage";

const base = {
  space_id: "t1",
  target_id: null,
  problem_id: null,
  uses_credit: false,
  done_today: false,
} satisfies Partial<Step>;

const today: Today = {
  steps: [
    {
      ...base,
      kind: "mix",
      title: "A mixed set in System design",
      reason: "3 questions you missed last time come back first.",
      done_today: true,
    },
    {
      ...base,
      kind: "coding",
      title: "Two gifts on a budget",
      reason: "Two pointers, easy. 1 of 10 solved so far.",
      space_id: "t2",
      target_id: "c2",
    },
    {
      ...base,
      kind: "mock",
      title: "A mock interview: A URL shortener",
      reason: "You haven't taken one yet.",
      problem_id: "url-shortener",
      uses_credit: true,
    },
  ],
  tracks: [
    {
      id: "t1",
      name: "System design",
      topics: 13,
      questions: 111,
      answered: 30,
      right: 27,
      coding: 0,
      coding_solved: 0,
      mock_problems: 4,
      mocks_done: 2,
    },
  ],
};

function renderToday() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/today"]}>
        <Routes>
          <Route path="/today" element={<TodayPage />} />
          <Route path="/sets/:setId" element={<p>Set page</p>} />
          <Route path="/coding/:problemId" element={<p>Coding page</p>} />
          <Route path="/mock/:interviewId" element={<p>Mock page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("the plan shows each step with its reason, its cost and what's done today", async () => {
  let since: string | null = null;
  serve({
    "GET /api/today": (request) => {
      since = new URL(request.url).searchParams.get("since");
      return today;
    },
  });
  renderToday();

  expect(
    await screen.findByText("1 of 3 done today. Next: Two gifts on a budget."),
  ).toBeInTheDocument();
  expect(new Date(since!).getHours()).toBe(0); // the day began at local midnight

  const plan = within(screen.getByRole("heading", { name: "Your plan" }).parentElement!);
  expect(plan.getByText("Done today")).toBeInTheDocument();
  expect(plan.getByText(/3 questions you missed last time come back first/)).toBeInTheDocument();
  expect(plan.getByText("· API credit: under 1¢ an interview")).toBeInTheDocument();
  expect(plan.getByRole("button", { name: "Another: A mixed set in System design" })).toBeEnabled();
  expect(plan.getByRole("link", { name: "Solve: Two gifts on a budget" })).toHaveAttribute(
    "href",
    "/coding/c2",
  );

  expect(screen.getByRole("link", { name: /System design/ })).toHaveAttribute("href", "/drills/t1");
  expect(screen.getByText("27 of 111 questions right")).toBeInTheDocument();
  expect(screen.getByText("2 mock interviews done")).toBeInTheDocument();
});

test("a mixed set is made, then opened", async () => {
  const user = userEvent.setup();
  let asked: unknown;
  serve({
    "GET /api/today": () => today,
    "POST /api/spaces/t1/mixes": async (request) => {
      asked = await request.json();
      return { id: "s9", space_id: "t1" };
    },
  });
  renderToday();

  await user.click(await screen.findByRole("button", { name: /A mixed set in System design/ }));
  expect(await screen.findByText("Set page")).toBeInTheDocument();
  expect(asked).toEqual({ count: 10 });
});

test("a mock interview is started on its problem, then opened", async () => {
  const user = userEvent.setup();
  let asked: unknown;
  serve({
    "GET /api/today": () => today,
    "POST /api/spaces/t1/mock-interviews": async (request) => {
      asked = await request.json();
      return { id: "m9", space_id: "t1" };
    },
  });
  renderToday();

  await user.click(await screen.findByRole("button", { name: /A mock interview/ }));
  expect(await screen.findByText("Mock page")).toBeInTheDocument();
  expect(asked).toEqual({ problem_id: "url-shortener" });
});

test("with nothing loaded, the page says how to load it", async () => {
  serve({ "GET /api/today": () => ({ steps: [], tracks: [] }) });
  renderToday();
  expect(await screen.findByText(/No interview prep is loaded/)).toBeInTheDocument();
});
