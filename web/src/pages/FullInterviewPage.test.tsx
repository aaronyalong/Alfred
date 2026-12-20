import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { FullReport, PartResult } from "../api/client";
import { SessionBar } from "../components/SessionBar";
import { serve } from "../test-api";
import { FullInterviewPage, FullInterviewStart } from "./FullInterviewPage";

const part = (fields: Partial<PartResult>): PartResult => ({
  kind: "coding",
  label: "Coding",
  title: "Two gifts on a budget",
  minutes: 25,
  space_id: "t1",
  target_id: "c1",
  problem_id: null,
  started_at: null,
  ended_at: null,
  rating: null,
  pending: false,
  lines: [],
  ...fields,
});

const design = part({
  kind: "design",
  label: "System design",
  title: "A URL shortener",
  target_id: null,
  problem_id: "url-shortener",
});

/** An interview whose first part started a moment ago. */
function underWay(): FullReport {
  return {
    id: "f1",
    status: "under_way",
    created_at: new Date().toISOString(),
    current: 0,
    parts: [part({ started_at: new Date().toISOString() }), design],
    pending: false,
    focus_next: null,
  };
}

const finished: FullReport = {
  id: "f0",
  status: "done",
  created_at: "2026-12-18T10:00:00Z",
  current: null,
  pending: true,
  focus_next: null,
  parts: [
    part({
      started_at: "2026-12-18T10:00:00Z",
      ended_at: "2026-12-18T10:31:00Z",
      rating: "solid",
      lines: ["Solved on the second submission.", "Ran 6 minutes over."],
    }),
    { ...design, target_id: "m1", started_at: "2026-12-18T10:31:00Z", pending: true },
  ],
};

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <SessionBar />
        <Routes>
          <Route path="/interview" element={<FullInterviewStart />} />
          <Route path="/interview/:interviewId" element={<FullInterviewPage />} />
          <Route path="/coding/:id" element={<p>The coding page</p>} />
          <Route path="/mock/:id" element={<p>The mock interview page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("an interview is started from its page, and opens on the first part", async () => {
  const user = userEvent.setup();
  let started = false;
  serve({
    "GET /api/full-interviews": () => (started ? [underWay(), finished] : [finished]),
    "POST /api/full-interviews": () => {
      started = true;
      return underWay();
    },
  });
  renderAt("/interview");

  expect(screen.getByText("1. Coding")).toBeInTheDocument();
  expect(screen.getByText(/API credit: about 2¢/)).toBeInTheDocument();
  // The one taken before is listed with how it went; no bar while none is under way.
  expect(await screen.findByText(/Coding: solid$/)).toBeInTheDocument();
  expect(screen.queryByRole("complementary", { name: "Full interview" })).not.toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Start the interview" }));
  expect(await screen.findByText("The coding page")).toBeInTheDocument();

  const bar = await screen.findByRole("complementary", { name: "Full interview" });
  expect(within(bar).getByText("Full interview · part 1 of 2")).toBeInTheDocument();
  expect(within(bar).getByText("Coding: Two gifts on a budget")).toBeInTheDocument();
  expect(within(bar).getByRole("timer")).toHaveTextContent(/^2[45] minutes left$/);
  // Already on the part's page, so there is no link back to it.
  expect(within(bar).queryByRole("link", { name: "Back to this part" })).not.toBeInTheDocument();
});

test("finishing a part starts the next one's clock and opens it", async () => {
  const user = userEvent.setup();
  const first = underWay();
  const second: FullReport = {
    ...first,
    current: 1,
    parts: [
      { ...first.parts[0]!, ended_at: new Date().toISOString() },
      { ...design, target_id: "m1", started_at: new Date().toISOString() },
    ],
  };
  let now = first;
  const calls = serve({
    "GET /api/full-interviews": () => [now],
    "GET /api/full-interviews/f1": () => now,
    "POST /api/full-interviews/f1/next": () => {
      now = second;
      return second;
    },
  });
  renderAt("/interview/f1");

  expect(await screen.findByRole("heading", { name: "Your interview so far" })).toBeInTheDocument();
  expect(screen.getByText("Under way")).toBeInTheDocument();
  expect(screen.getByText("Not reached")).toBeInTheDocument();
  const bar = await screen.findByRole("complementary", { name: "Full interview" });
  expect(within(bar).getByRole("link", { name: "Back to this part" })).toHaveAttribute(
    "href",
    "/coding/c1",
  );

  await user.click(within(bar).getByRole("button", { name: "Finish this part" }));
  expect(await screen.findByText("The mock interview page")).toBeInTheDocument();
  expect(calls).toContain("POST /api/full-interviews/f1/next");
  expect(await within(bar).findByText("System design: A URL shortener")).toBeInTheDocument();
  expect(within(bar).getByRole("button", { name: "Finish the interview" })).toBeInTheDocument();
});

test("a part that can't end yet says why", async () => {
  const user = userEvent.setup();
  serve({
    "GET /api/full-interviews": () => [underWay()],
    "GET /api/full-interviews/f1": () => underWay(),
    "POST /api/full-interviews/f1/next": () =>
      new Response(JSON.stringify({ detail: "Wait for the interviewer's reply first." }), {
        status: 409,
        headers: { "content-type": "application/json" },
      }),
  });
  renderAt("/interview/f1");

  const bar = await screen.findByRole("complementary", { name: "Full interview" });
  await user.click(within(bar).getByRole("button", { name: "Finish this part" }));
  expect(await within(bar).findByRole("alert")).toHaveTextContent(
    "Wait for the interviewer's reply first.",
  );
});

test("the report fills in as the scorecard arrives, then says what to work on", async () => {
  let reads = 0;
  serve({
    "GET /api/full-interviews": () => [],
    "GET /api/full-interviews/f0": () => {
      reads += 1;
      if (reads === 1) return finished;
      return {
        ...finished,
        pending: false,
        focus_next: "Work on system design first: the estimate was skipped.",
        parts: [
          finished.parts[0],
          {
            ...finished.parts[1],
            ended_at: "2026-12-18T10:55:00Z",
            pending: false,
            rating: "needs_work",
            lines: ["Scale and numbers: needs work."],
          },
        ],
      };
    },
  });
  renderAt("/interview/f0");

  expect(await screen.findByRole("heading", { name: "Your interview report" })).toBeInTheDocument();
  expect(screen.getByText(/I'm still writing part of the report/)).toBeInTheDocument();
  expect(screen.getByText("Solid")).toBeInTheDocument();
  expect(screen.getByText("Ran 6 minutes over.")).toBeInTheDocument();
  expect(screen.getByText("Still being written…")).toBeInTheDocument();

  expect(
    await screen.findByText(
      "Work on system design first: the estimate was skipped.",
      {},
      { timeout: 4000 },
    ),
  ).toBeInTheDocument();
  expect(screen.getByText("Needs work")).toBeInTheDocument();
  expect(screen.getByText("Scale and numbers: needs work.")).toBeInTheDocument();
  expect(screen.queryByText("Still being written…")).not.toBeInTheDocument();
  expect(
    screen.getByRole("link", { name: "Open the interview and its scorecard" }),
  ).toHaveAttribute("href", "/mock/m1");
  expect(document.title).toBe("Full interview · Alfred");
}, 15000);
