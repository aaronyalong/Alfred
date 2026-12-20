import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import type { DocumentOut, ImportOut, SetSummary, SpaceDetail } from "../api/client";
import { serve } from "../test-api";
import { AboutYouPage } from "./AboutYouPage";

const created = "2026-12-15T10:00:00Z";

const space: SpaceDetail = {
  id: "p1",
  kind: "personal",
  name: "About you",
  sets: [],
  imports: [],
  problems: [],
  mock_interviews: [],
  coding: [],
  strengths: [],
  documents: [],
  review: { questions: 0, answered: 0, due: 0 },
};

const page: DocumentOut = {
  id: "d1",
  name: "Ledger",
  url: "https://www.sam.example/projects/ledger/",
  status: "ready",
  error: null,
  format: "html",
  unit: "section",
  pages: 6,
  flagged_pages: 0,
  topics: 4,
  created_at: created,
};

const done: ImportOut = {
  id: "i1",
  kind: "website",
  source: "https://sam.example",
  status: "done",
  error: null,
  documents: 1,
  skipped: ["sam.example/old was not found (404)."],
  created_at: created,
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/about-you"]}>
        <Routes>
          <Route path="/about-you" element={<AboutYouPage />} />
          <Route path="/sets/:setId" element={<p>The round</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("the first import creates the About you space, then imports each source", async () => {
  const user = userEvent.setup();
  const spaces: SpaceDetail[] = [];
  const imported: unknown[] = [];
  const calls = serve({
    "GET /api/spaces": () => spaces.map(({ id, kind, name }) => ({ id, kind, name })),
    "POST /api/spaces": async (request) => {
      expect(await request.json()).toEqual({ name: "About you", kind: "personal" });
      spaces.push(space);
      return { ...space, documents: 0, sets: 0, created_at: created };
    },
    "POST /api/spaces/p1/imports": async (request) => {
      imported.push(await request.json());
      return { ...done, status: "queued", documents: null, skipped: [] };
    },
    "GET /api/spaces/p1": () => space,
  });
  renderPage();

  expect(await screen.findByText(/Point me at your website and GitHub/)).toBeInTheDocument();
  await user.type(screen.getByLabelText("Your website"), "sam.example");
  await user.type(screen.getByLabelText("GitHub username"), "@sam");
  await user.click(screen.getByRole("button", { name: "Read them" }));

  expect(await screen.findByRole("heading", { name: "What I've read" })).toBeInTheDocument();
  expect(imported).toEqual([
    { kind: "website", source: "sam.example" },
    { kind: "github", source: "@sam" },
  ]);
  expect(calls).toContain("POST /api/spaces");
});

test("shows what each import found, and the documents with where they came from", async () => {
  serve({
    "GET /api/spaces": () => [{ id: "p1", kind: "personal", name: "About you" }],
    "GET /api/spaces/p1": () => ({ ...space, imports: [done], documents: [page] }),
  });
  renderPage();

  expect(await screen.findByText(/I've read 1 document about you/)).toBeInTheDocument();
  expect(screen.getByText("found 1 document · 1 note")).toBeInTheDocument();
  expect(screen.getByText("sam.example/old was not found (404).")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "sam.example/projects/ledger" })).toHaveAttribute(
    "href",
    page.url,
  );
  expect(screen.getByText("6 sections · 4 topics")).toBeInTheDocument();
});

test("a refused address is explained", async () => {
  const user = userEvent.setup();
  serve({
    "GET /api/spaces": () => [{ id: "p1", kind: "personal", name: "About you" }],
    "GET /api/spaces/p1": () => space,
    "POST /api/spaces/p1/imports": () =>
      new Response(
        JSON.stringify({ detail: [{ msg: "Enter a web address, like example.com." }] }),
        {
          status: 422,
        },
      ),
  });
  renderPage();

  await user.type(await screen.findByLabelText("Your website"), "not a site");
  await user.click(screen.getByRole("button", { name: "Read them" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Enter a web address, like example.com.",
  );
});

test("a round is started over everything read so far, and opened", async () => {
  const user = userEvent.setup();
  let asked: unknown;
  serve({
    "GET /api/spaces": () => [{ id: "p1", kind: "personal", name: "About you" }],
    "GET /api/spaces/p1": () => ({ ...space, documents: [page] }),
    "POST /api/spaces/p1/sets": async (request) => {
      asked = await request.json();
      return { id: "s9" };
    },
  });
  renderPage();

  expect(
    await screen.findByText(/Ready for 5 questions an interviewer would ask/),
  ).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Start an interview round" }));

  expect(await screen.findByText("The round")).toBeInTheDocument();
  expect(asked).toEqual({ document_ids: ["d1"], count: 5, format: "interview" });
});

test("past rounds say whether they've been taken, so they can be retaken for free", async () => {
  const round: SetSummary = {
    id: "s1",
    name: "Interview round 1",
    status: "ready",
    error: null,
    count: 5,
    format: "interview",
    questions: 5,
    last_score: null,
    answered: 3,
    origin: "generated",
    document_ids: [],
    created_at: created,
  };
  serve({
    "GET /api/spaces": () => [{ id: "p1", kind: "personal", name: "About you" }],
    "GET /api/spaces/p1": () => ({
      ...space,
      documents: [page],
      sets: [round, { ...round, id: "s2", name: "Interview round 2", answered: 0 }],
    }),
  });
  renderPage();

  expect(await screen.findByText("3 of 5 answered")).toBeInTheDocument();
  expect(screen.getByText("Not taken yet")).toBeInTheDocument();
});
