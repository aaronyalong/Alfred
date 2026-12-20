import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { Step, Today } from "../api/client";
import { serve } from "../test-api";
import { HomePage } from "./HomePage";

const base = {
  space_id: "t1",
  target_id: null,
  problem_id: null,
  preview: null,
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
      preview: "def two_gifts(prices, budget):",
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
      due: 4,
      coding: 0,
      coding_solved: 0,
      mock_problems: 4,
      mocks_done: 2,
    },
    {
      id: "t2",
      name: "SWE fundamentals",
      topics: 9,
      questions: 56,
      answered: 0,
      right: 0,
      due: 0,
      coding: 10,
      coding_solved: 1,
      mock_problems: 0,
      mocks_done: 0,
    },
  ],
  weak_spots: [{ space_id: "t1", track: "System design", topic: "Caching", answered: 4, right: 1 }],
  activity: [0, 2, 1],
  streak: 2,
};

const courses = [{ id: "c1", name: "Cloud Computing", kind: "course", documents: 2, sets: 1 }];

function routes(extra: Parameters<typeof serve>[0] = {}) {
  return { "GET /api/today": () => today, "GET /api/spaces": () => courses, ...extra };
}

function renderHome() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/sets/:setId" element={<p>Set page</p>} />
          <Route path="/coding/:problemId" element={<p>Coding page</p>} />
          <Route path="/mock/:interviewId" element={<p>Mock page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/** The middle of the hub: Alfred, what it says, and the numbered buttons. */
async function center() {
  const heading = await screen.findByRole("heading", { level: 1 });
  return within(heading.closest(".hub-center") as HTMLElement);
}

test("Alfred says where today stands and what's next, with the plan as numbered buttons", async () => {
  let since: string | null = null;
  serve(
    routes({
      "GET /api/today": (request) => {
        since = new URL(request.url).searchParams.get("since");
        return today;
      },
    }),
  );
  renderHome();

  const hub = await center();
  expect(hub.getByRole("heading", { level: 1 })).toHaveTextContent(/1 down, 2 to go\.$/);
  expect(new Date(since!).getHours()).toBe(0); // the day began at local midnight
  expect(hub.getByText("Two gifts on a budget")).toHaveClass("bubble-focus");
  expect(hub.getByText(/Then: A mock interview: A URL shortener\./)).toBeInTheDocument();

  expect(hub.getByRole("button", { name: /A mixed set in System design/ })).toHaveTextContent(
    "1Start the mixed set",
  );
  expect(hub.getByRole("link", { name: /Two gifts on a budget/ })).toHaveAttribute(
    "href",
    "/coding/c2",
  );
  expect(hub.getByRole("button", { name: /A URL shortener/ })).toHaveTextContent(
    "3Start the mock interview",
  );
});

test("the cards beside Alfred show the coding problem and the mock interview", async () => {
  serve(routes());
  renderHome();

  const coding = within((await screen.findByText("coding · free")).closest("article")!);
  expect(coding.getByRole("heading", { name: "Two gifts on a budget" })).toBeInTheDocument();
  expect(coding.getByLabelText("The function to write")).toHaveTextContent(
    "def two_gifts(prices, budget):",
  );
  expect(coding.getByRole("link", { name: /Two gifts/ })).toHaveTextContent("Open editor");

  const mock = within(
    screen.getByText("mock interview · API credit: under 1¢ an interview").closest("article")!,
  );
  expect(mock.getByRole("heading", { name: "A URL shortener" })).toBeInTheDocument();
  expect(mock.getByRole("button", { name: /A URL shortener/ })).toHaveTextContent(
    "Start interview",
  );
  // The questions are what the bubble is about, so they get no card of their own.
  expect(screen.queryByText("questions · free")).not.toBeInTheDocument();
});

test("progress, activity, courses, tracks and weak spots sit around the plan", async () => {
  serve(routes());
  renderHome();

  const ring = within(await screen.findByRole("article", { name: "Questions right, by track" }));
  expect(ring.getByText("of 167 right").previousSibling).toHaveTextContent("27");
  expect(ring.getByText("SWE fundamentals").nextSibling).toHaveTextContent("0");

  expect(screen.getByText("day streak").previousSibling).toHaveTextContent("2");
  expect(screen.getByRole("img", { name: "Practice on 2 days of the last 3" })).toBeInTheDocument();
  const week = within(screen.getByRole("list", { name: "This week" }));
  expect(week.getByText("Today: practised")).toBeInTheDocument();
  expect(screen.getByText("90%")).toBeInTheDocument(); // 27 of the 30 answered

  expect(await screen.findByRole("link", { name: /Cloud Computing/ })).toHaveAttribute(
    "href",
    "/courses/c1",
  );
  expect(screen.getByRole("link", { name: /System design\s*27\/111 · 4 due/ })).toHaveAttribute(
    "href",
    "/drills/t1",
  );
  expect(screen.getByRole("link", { name: /Full interview/ })).toHaveAttribute(
    "href",
    "/interview",
  );
  expect(screen.getByRole("link", { name: /SWE fundamentals.*1\/10 coded/ })).toHaveAttribute(
    "href",
    "/drills/t2",
  );
  expect(screen.getByRole("link", { name: /Caching\s*25%/ })).toHaveAttribute("href", "/drills/t1");
});

test("a mixed set is made, then opened", async () => {
  const user = userEvent.setup();
  let asked: unknown;
  serve(
    routes({
      "POST /api/spaces/t1/mixes": async (request) => {
        asked = await request.json();
        return { id: "s9", space_id: "t1" };
      },
    }),
  );
  renderHome();

  await user.click((await center()).getByRole("button", { name: /A mixed set in System design/ }));
  expect(await screen.findByText("Set page")).toBeInTheDocument();
  expect(asked).toEqual({ count: 10 });
});

test("a course whose questions are due is reviewed as a mixed set of its own", async () => {
  const user = userEvent.setup();
  const calls = serve({
    ...routes({ "POST /api/spaces/c1/mixes": () => ({ id: "s8", space_id: "c1" }) }),
    "GET /api/today": () => ({
      ...today,
      steps: [
        {
          ...base,
          kind: "course",
          title: "Review Cloud Computing",
          reason: "4 questions are due again.",
          space_id: "c1",
        },
        ...today.steps,
      ],
    }),
  });
  renderHome();

  await user.click((await center()).getByRole("button", { name: /Review Cloud Computing/ }));
  expect(await screen.findByText("Set page")).toBeInTheDocument();
  expect(calls).toContain("POST /api/spaces/c1/mixes");
  expect(document.title).toBe("Alfred");
});

test("a mock interview is started on its problem, then opened", async () => {
  const user = userEvent.setup();
  let asked: unknown;
  serve(
    routes({
      "POST /api/spaces/t1/mock-interviews": async (request) => {
        asked = await request.json();
        return { id: "m9", space_id: "t1" };
      },
    }),
  );
  renderHome();

  await user.click((await center()).getByRole("button", { name: /A URL shortener/ }));
  expect(await screen.findByText("Mock page")).toBeInTheDocument();
  expect(asked).toEqual({ problem_id: "url-shortener" });
});

test("a number key opens that step of the plan", async () => {
  const user = userEvent.setup();
  serve(routes());
  renderHome();

  await center();
  await user.keyboard("2");
  expect(await screen.findByText("Coding page")).toBeInTheDocument();
});

test("with nothing loaded, the page says how to load it", async () => {
  serve(
    routes({
      "GET /api/today": () => ({ steps: [], tracks: [], weak_spots: [], activity: [], streak: 0 }),
      "GET /api/spaces": () => [],
    }),
  );
  renderHome();
  expect(await screen.findByText(/No interview prep is loaded/)).toBeInTheDocument();
  expect(screen.getByText("day streak").previousSibling).toHaveTextContent("0");
  expect(screen.getByText(/None yet\. Topics show up here/)).toBeInTheDocument();
  expect(await screen.findByText(/No courses yet/)).toBeInTheDocument();
});
