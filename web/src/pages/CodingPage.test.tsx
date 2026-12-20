import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { CodingDetail } from "../api/client";
import type { Job, Report, SpeedJob, SpeedReport } from "../coding/runner";
import { serve } from "../test-api";
import { CodingPage } from "./CodingPage";

// No CodeMirror and no Python here: a textarea, and a runner that answers from the test.
vi.mock("../components/CodeEditor", () => ({
  CodeEditor: (props: { value: string; onChange: (v: string) => void; label: string }) => (
    <textarea
      aria-label={props.label}
      value={props.value}
      onChange={(e) => props.onChange(e.target.value)}
    />
  ),
}));

const runs: Job[] = [];
const speedRuns: SpeedJob[] = [];
let answer: (job: Job) => Report = () => ({ error: null, results: [] });
let speedAnswer: SpeedReport = { error: null, passed: true, seconds: 0.25 };
vi.mock("../coding/runner", () => ({
  SPEED_LIMIT_MS: 5000,
  runner: {
    loaded: true,
    load: async () => undefined,
    run: async (job: Job) => {
      runs.push(job);
      return answer(job);
    },
    speed: async (job: SpeedJob) => {
      speedRuns.push(job);
      return speedAnswer;
    },
  },
}));

const problem: CodingDetail = {
  id: "c1",
  title: "Two gifts on a budget",
  pattern: "two_pointers",
  pattern_label: "Two pointers",
  difficulty: "easy",
  submissions: 0,
  solved: false,
  due_again: false,
  space_id: "t1",
  space_name: "SWE fundamentals",
  function: "best_pair",
  statement: "Return the largest total of two gifts at most `budget`.\n\n- `prices` is sorted.",
  starter: "def best_pair(prices, budget):\n    ...\n",
  solution: "def best_pair(prices, budget):\n    return 42\n",
  complexity: "O(n) time, O(1) extra space",
  hints: ["Use that the list is sorted.", "Move one end at a time."],
  compare: "exact",
  params: [],
  returns: "plain",
  speed: null,
  examples: [{ args: [[10, 20, 30, 40], 55], expected: 50, explanation: "10 + 40." }],
  tests: [
    { args: [[1, 2], 3], expected: 3, explanation: "" },
    { args: [[], 10], expected: -1, explanation: "" },
  ],
  last_code: null,
  history: [],
};

const pass = { passed: true, got: "50", error: null, stdout: "" };

function renderProblem() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/coding/c1"]}>
        <Routes>
          <Route path="/coding/:problemId" element={<CodingPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  runs.length = 0;
  speedRuns.length = 0;
  localStorage.clear();
});

test("the statement, examples and hints are shown, and the starter code is ready", async () => {
  const user = userEvent.setup();
  serve({ "GET /api/coding/c1": () => problem });
  renderProblem();

  expect(await screen.findByRole("heading", { name: "Two gifts on a budget" })).toBeInTheDocument();
  expect(screen.getByText("budget", { selector: "code" })).toBeInTheDocument();
  expect(screen.getByText(/best_pair\(\[10, 20, 30, 40\], 55\)/)).toBeInTheDocument();
  expect(screen.getByLabelText("Your code")).toHaveValue(problem.starter);

  expect(screen.queryByText("Use that the list is sorted.")).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Show a hint (2 left)" }));
  expect(screen.getByText("Use that the list is sorted.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Another hint (1 left)" })).toBeInTheDocument();
});

test("running the examples runs only them and records nothing", async () => {
  const user = userEvent.setup();
  const calls = serve({ "GET /api/coding/c1": () => problem });
  answer = () => ({ error: null, results: [pass] });
  renderProblem();

  await user.click(await screen.findByRole("button", { name: "Run examples" }));
  expect(
    await screen.findByText("The example passes. Submit to run the hidden tests too."),
  ).toBeInTheDocument();
  expect(runs[0]!.cases).toEqual([{ args: [[10, 20, 30, 40], 55], expected: 50 }]);
  expect(runs[0]!.code).toBe(problem.starter);
  expect(calls.filter((c) => c.startsWith("POST"))).toEqual([]);
});

test("a submission runs every case, shows what failed and is recorded", async () => {
  const user = userEvent.setup();
  let sent: unknown;
  serve({
    "GET /api/coding/c1": () => problem,
    "POST /api/coding/c1/submissions": async (request) => {
      sent = await request.json();
      return {
        id: "s1",
        outcome: "failed",
        passed: 2,
        total: 3,
        created_at: "2026-12-16T10:00:00Z",
      };
    },
  });
  answer = () => ({
    error: null,
    results: [
      pass,
      { passed: true, got: "3", error: null, stdout: "" },
      { passed: false, got: null, error: "IndexError: list index out of range", stdout: "hi\n" },
    ],
  });
  renderProblem();

  const editor = await screen.findByLabelText("Your code");
  await user.clear(editor);
  await user.type(editor, "def best_pair(p, b): return -1");
  await user.click(screen.getByRole("button", { name: "Submit" }));

  expect(await screen.findByText("2 of 3 cases pass.")).toBeInTheDocument();
  expect(runs[0]!.cases).toHaveLength(3);
  expect(screen.getByText("Test 2", { exact: false })).toBeInTheDocument();
  expect(screen.getByText("IndexError: list index out of range")).toBeInTheDocument();
  expect(screen.getByLabelText("Test 2 printed")).toHaveTextContent("hi");
  await vi.waitFor(() =>
    expect(sent).toEqual({
      code: "def best_pair(p, b): return -1",
      total: 3,
      outcome: "failed",
      passed: 2,
    }),
  );
  // The draft is kept in the browser, for coming back later.
  expect(localStorage.getItem("alfred.code.c1")).toBe("def best_pair(p, b): return -1");
});

test("the last submission's code comes back, and code that loops forever is stopped", async () => {
  const user = userEvent.setup();
  serve({
    "GET /api/coding/c1": () => ({
      ...problem,
      last_code: "def best_pair(p, b):\n    while True: pass\n",
    }),
    "POST /api/coding/c1/submissions": () => ({
      id: "s2",
      outcome: "timeout",
      passed: 0,
      total: 3,
      created_at: "2026-12-16T10:00:00Z",
    }),
  });
  answer = () => ({ error: null, results: [], timedOut: true });
  renderProblem();

  expect(await screen.findByLabelText("Your code")).toHaveValue(
    "def best_pair(p, b):\n    while True: pass\n",
  );
  await user.click(screen.getByRole("button", { name: "Submit" }));
  expect(await screen.findByText(/ran longer than the time limit/)).toBeInTheDocument();
});

const timed: CodingDetail = {
  ...problem,
  params: ["linked_list", "plain"],
  returns: "linked_list",
  speed: { note: "100,000 prices", make: "def make(): ..." },
};

function serveTimed(extra: Partial<CodingDetail> = {}) {
  const sent: unknown[] = [];
  serve({
    "GET /api/coding/c1": () => ({ ...timed, ...extra }),
    "POST /api/coding/c1/submissions": async (request) => {
      const body = (await request.json()) as { outcome: string; passed: number; total: number };
      sent.push(body);
      return { id: "s1", created_at: "2026-12-17T10:00:00Z", ...body };
    },
  });
  return sent;
}

test("once every case passes, the speed test runs and counts as one more check", async () => {
  const user = userEvent.setup();
  const sent = serveTimed();
  answer = () => ({ error: null, results: [pass, pass, pass] });
  speedAnswer = { error: null, passed: true, seconds: 0.25 };
  renderProblem();

  expect(await screen.findByText(/your code runs on 100,000 prices, with 5 seconds/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Submit" }));

  expect(
    await screen.findByText("All 3 cases and the speed test pass. Solved."),
  ).toBeInTheDocument();
  expect(screen.getByText("Passed in 0.25 s.")).toBeInTheDocument();
  expect(runs[0]!.shapes).toEqual({ params: ["linked_list", "plain"], returns: "linked_list" });
  expect(speedRuns).toEqual([
    {
      code: problem.starter,
      function: "best_pair",
      solution: problem.solution,
      make: "def make(): ...",
      compare: "exact",
      shapes: { params: ["linked_list", "plain"], returns: "linked_list" },
    },
  ]);
  await vi.waitFor(() =>
    expect(sent).toEqual([{ code: problem.starter, outcome: "passed", passed: 4, total: 4 }]),
  );
});

test("code that is right but too slow is told so, and isn't solved", async () => {
  const user = userEvent.setup();
  const sent = serveTimed();
  answer = () => ({ error: null, results: [pass, pass, pass] });
  speedAnswer = { error: null, passed: false, seconds: null, timedOut: true };
  renderProblem();

  await user.click(await screen.findByRole("button", { name: "Submit" }));
  expect(await screen.findByText(/the speed test was stopped after 5 seconds/)).toHaveClass("bad");
  expect(screen.getByText("Stopped after 5 seconds.")).toBeInTheDocument();
  await vi.waitFor(() =>
    expect(sent).toEqual([{ code: problem.starter, outcome: "timeout", passed: 3, total: 4 }]),
  );
});

test("the speed test waits for every case to pass, and examples never run it", async () => {
  const user = userEvent.setup();
  const sent = serveTimed();
  answer = (job) => ({
    error: null,
    results: job.cases.map((_, n) => (n === 0 ? pass : { ...pass, passed: false })),
  });
  renderProblem();

  await user.click(await screen.findByRole("button", { name: "Run examples" }));
  expect(await screen.findByText(/The example passes/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Submit" }));
  expect(await screen.findByText("1 of 3 cases pass.")).toBeInTheDocument();
  expect(speedRuns).toEqual([]);
  expect(screen.queryByText("Speed test", { selector: ".case-label" })).not.toBeInTheDocument();
  await vi.waitFor(() =>
    expect(sent).toEqual([{ code: problem.starter, outcome: "failed", passed: 1, total: 4 }]),
  );
});

test("a solved problem that is due again offers a fresh start", async () => {
  const user = userEvent.setup();
  serveTimed({ solved: true, due_again: true, last_code: "def best_pair(p, b): return 50\n" });
  renderProblem();

  expect(await screen.findByLabelText("Your code")).toHaveValue("def best_pair(p, b): return 50\n");
  expect(screen.getByText(/it's due again/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Start from the starter code" }));
  expect(screen.getByLabelText("Your code")).toHaveValue(problem.starter);
});

const submitted = {
  id: "s9",
  outcome: "passed" as const,
  passed: 3,
  total: 3,
  review_status: null,
  review: null,
  review_error: null,
  created_at: "2026-12-19T10:00:00Z",
};

test("a review is written only when asked for, then shown with what to change", async () => {
  const user = userEvent.setup();
  let polls = 0;
  const calls = serve({
    "GET /api/coding/c1": () => ({ ...problem, submissions: 1, history: [submitted] }),
    "POST /api/coding/submissions/s9/review": () => ({ ...submitted, review_status: "queued" }),
    "GET /api/coding/submissions/s9": () => {
      polls += 1;
      if (polls === 1) return { ...submitted, review_status: "working" };
      return {
        ...submitted,
        review_status: "ready",
        review: {
          summary: "Correct, but it checks every pair.",
          time: "O(n²)",
          space: "O(1)",
          optimal: false,
          went_well: ["Clear names."],
          to_improve: ["Use that `prices` is sorted."],
          notes: [],
        },
      };
    },
  });
  renderProblem();

  const ask = await screen.findByRole("button", { name: "Review my code" });
  expect(screen.getByText("API credit: under 1¢ a review")).toBeInTheDocument();
  expect(calls.filter((c) => c.includes("review"))).toEqual([]);

  await user.click(ask);
  expect(await screen.findByText("Reading your code…")).toBeInTheDocument();

  const review = await screen.findByRole("region", { name: "Alfred's review" }, { timeout: 4000 });
  expect(within(review).getByText("Correct, but it checks every pair.")).toBeInTheDocument();
  expect(within(review).getByText("O(n²) time · O(1) space")).toBeInTheDocument();
  expect(within(review).getByText("Slower than the reference")).toBeInTheDocument();
  expect(within(review).getByText("Clear names.")).toBeInTheDocument();
  expect(within(review).getByText("prices", { selector: "code" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Review my code" })).not.toBeInTheDocument();
  expect(polls).toBe(2);
}, 15000);

test("a review that failed says why and can be tried again", async () => {
  serve({
    "GET /api/coding/c1": () => ({
      ...problem,
      submissions: 1,
      history: [
        {
          ...submitted,
          review_status: "failed",
          review_error: "The API account is out of credit.",
        },
      ],
    }),
    "GET /api/coding/submissions/s9": () => ({
      ...submitted,
      review_status: "failed",
      review_error: "The API account is out of credit.",
    }),
  });
  renderProblem();

  expect(await screen.findByRole("button", { name: "Try the review again" })).toBeInTheDocument();
  expect(screen.getByRole("alert")).toHaveTextContent("The API account is out of credit.");
});
