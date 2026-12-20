import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { DocumentOut, SetSummary, SpaceDetail } from "../api/client";
import { serve } from "../test-api";
import { TrackPage } from "./TrackPage";

const created = "2026-12-15T10:00:00Z";

function notes(id: string, name: string): DocumentOut {
  return {
    id,
    name,
    url: null,
    status: "ready",
    error: null,
    format: "markdown",
    unit: "section",
    pages: 5,
    flagged_pages: 0,
    topics: 5,
    created_at: created,
  };
}

function bank(id: string, documentId: string, name: string): SetSummary {
  return {
    id,
    name,
    status: "ready",
    error: null,
    count: 9,
    format: "mixed",
    origin: "bank",
    document_ids: [documentId],
    questions: 9,
    last_score: null,
    answered: 0,
    created_at: created,
  };
}

const track: SpaceDetail = {
  id: "t1",
  kind: "drills",
  name: "AI engineering",
  imports: [],
  problems: [],
  mock_interviews: [],
  coding: [],
  strengths: [],
  review: { questions: 18, answered: 9, due: 2 },
  documents: [notes("d1", "Retrieval-augmented generation"), notes("d2", "Evals")],
  sets: [
    { ...bank("b1", "d1", "Retrieval-augmented generation"), last_score: { correct: 7, total: 9 } },
    bank("b2", "d2", "Evals"),
  ],
};

function renderTrack() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/drills/t1"]}>
        <Routes>
          <Route path="/drills/:trackId" element={<TrackPage />} />
          <Route path="/sets/:setId" element={<p>Set page</p>} />
          <Route path="/mock/:interviewId" element={<p>Mock page</p>} />
          <Route path="/coding/:problemId" element={<p>Coding page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => localStorage.clear());

test("by default, topics are practiced from the free bank", async () => {
  serve({ "GET /api/spaces/t1": () => track });
  renderTrack();

  expect(await screen.findByText("2 topics · 18 questions in the bank")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /The question bank/ })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(screen.getByText("5 sections · 9 questions in the bank · last 78%")).toBeInTheDocument();
  // Alfred suggests the topic not taken yet.
  expect(screen.getByText(/Start with Evals\?/)).toBeInTheDocument();
  const practice = screen.getAllByRole("link", { name: "Practice" });
  expect(practice.map((link) => link.getAttribute("href"))).toEqual(["/sets/b1", "/sets/b2"]);
  expect(screen.queryByRole("button", { name: /Write 10 new/ })).not.toBeInTheDocument();
});

test("switched to Claude, a topic gets new questions written from its notes", async () => {
  const user = userEvent.setup();
  let asked: unknown;
  serve({
    "GET /api/spaces/t1": () => track,
    "POST /api/spaces/t1/sets": async (request) => {
      asked = await request.json();
      return { ...bank("s9", "d2", "Evals"), origin: "generated", status: "queued" };
    },
  });
  renderTrack();

  await user.click(await screen.findByRole("button", { name: /New from Claude/ }));
  expect(screen.getByText(/That uses your API credit/)).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Practice" })).not.toBeInTheDocument();
  // The choice is remembered for the next visit.
  expect(localStorage.getItem("alfred.questionSource")).toBe("claude");

  await user.click(screen.getAllByRole("button", { name: "Write 10 new" })[1]!);

  expect(await screen.findByText("Set page")).toBeInTheDocument();
  expect(asked).toEqual({ document_ids: ["d2"], count: 10, format: "mixed" });
});

test("a topic's notes can be read on the page", async () => {
  const user = userEvent.setup();
  serve({
    "GET /api/spaces/t1": () => track,
    "GET /api/documents/d2/pages": () => ({
      id: "d2",
      name: "Evals",
      unit: "section",
      pages: [{ number: 1, text: "Why evals\n\nAn eval is a set of test inputs.", issues: [] }],
    }),
  });
  renderTrack();

  await user.click((await screen.findAllByRole("button", { name: "Notes" }))[1]!);

  expect(await screen.findByText("Notes · Evals")).toBeInTheDocument();
  expect(screen.getByText(/An eval is a set of test inputs/)).toBeInTheDocument();
});

test("a mixed set draws on every topic, for free, whichever source is chosen", async () => {
  const user = userEvent.setup();
  localStorage.setItem("alfred.questionSource", "claude");
  let asked: unknown;
  serve({
    "GET /api/spaces/t1": () => track,
    "POST /api/spaces/t1/mixes": async (request) => {
      asked = await request.json();
      return { ...bank("m1", "d1", "Mixed set 1"), origin: "mix", document_ids: ["d1", "d2"] };
    },
  });
  renderTrack();

  expect(
    await screen.findByText("2 due · 10 questions · due ones come back first · free"),
  ).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Start a mixed set" }));

  expect(await screen.findByText("Set page")).toBeInTheDocument();
  expect(asked).toEqual({ count: 10 });
});

test("mixed sets are listed on their own, not under a topic or Claude", async () => {
  const mixed = { ...bank("m1", "d1", "Mixed set 1"), origin: "mix" as const };
  serve({
    "GET /api/spaces/t1": () => ({
      ...track,
      sets: [...track.sets, { ...mixed, document_ids: ["d1", "d2"] }],
    }),
  });
  renderTrack();

  expect(await screen.findByRole("heading", { name: "Mixed sets" })).toBeInTheDocument();
  expect(screen.getByText("Mixed set 1")).toBeInTheDocument();
  expect(screen.getByText(/None yet\. Choose New from Claude/)).toBeInTheDocument();
  expect(screen.queryByText(/set from Claude/)).not.toBeInTheDocument();
});

test("a track with interview problems offers mock interviews, and lists past ones", async () => {
  const user = userEvent.setup();
  let asked: unknown;
  serve({
    "GET /api/spaces/t1": () => ({
      ...track,
      problems: [{ id: "chat", title: "A chat service", prompt: "Let's design a chat service." }],
      mock_interviews: [
        {
          id: "m0",
          problem_id: "chat",
          title: "A chat service",
          status: "done",
          stage: "deep_dives",
          answers: 12,
          overall: "strong",
          created_at: created,
        },
      ],
    }),
    "POST /api/spaces/t1/mock-interviews": async (request) => {
      asked = await request.json();
      return { id: "m1" };
    },
  });
  renderTrack();

  expect(await screen.findByRole("heading", { name: "Mock interview" })).toBeInTheDocument();
  expect(screen.getByText(/under 1¢ an interview/)).toBeInTheDocument();
  expect(screen.getByText("Strong answer · 12 answers")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Scorecard" })).toHaveAttribute("href", "/mock/m0");

  await user.click(screen.getByRole("button", { name: "Start" }));

  expect(await screen.findByText("Mock page")).toBeInTheDocument();
  expect(asked).toEqual({ problem_id: "chat" });
});

test("a track without problems shows no mock interviews", async () => {
  serve({ "GET /api/spaces/t1": () => track });
  renderTrack();

  await screen.findByText("2 topics · 18 questions in the bank");
  expect(screen.queryByRole("heading", { name: "Mock interview" })).not.toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Coding problems" })).not.toBeInTheDocument();
});

test("coding problems are listed by pattern, with what's solved", async () => {
  const user = userEvent.setup();
  const problem = {
    pattern: "two_pointers",
    pattern_label: "Two pointers",
    difficulty: "easy",
    submissions: 0,
    solved: false,
    due_again: false,
  } as const;
  serve({
    "GET /api/spaces/t1": () => ({
      ...track,
      coding: [
        { ...problem, id: "c1", title: "Two gifts on a budget", submissions: 1, solved: true },
        {
          ...problem,
          id: "c2",
          title: "Build order",
          pattern: "topological_sort",
          pattern_label: "Topological sort",
          difficulty: "medium",
        },
      ],
    }),
  });
  renderTrack();

  expect(await screen.findByRole("heading", { name: "Coding problems" })).toBeInTheDocument();
  expect(screen.getByText("1 of 2 solved")).toBeInTheDocument();
  expect(screen.getByText("Two pointers · Easy · solved")).toBeInTheDocument();
  expect(screen.getByText("Topological sort · Medium")).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: "Solve: Build order" }));
  expect(await screen.findByText("Coding page")).toBeInTheDocument();
});

test("a topic shows how its questions stand, once some are answered", async () => {
  serve({
    "GET /api/spaces/t1": () => ({
      ...track,
      strengths: [
        { document_id: track.documents[0]!.id, questions: 9, answered: 7, right: 5 },
        { document_id: track.documents[1]!.id, questions: 9, answered: 0, right: 0 },
      ],
    }),
  });
  renderTrack();

  expect(await screen.findByText("5 of 9 right · 2 to win back")).toBeInTheDocument();
  expect(screen.getAllByText(/of 9 right/)).toHaveLength(1); // nothing for the untouched topic
});
