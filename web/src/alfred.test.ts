import type { DocumentOut, ImportOut, SpaceDetail, SpaceSummary } from "./api/client";
import {
  aboutYouSuggestion,
  courseSuggestion,
  greeting,
  homeSuggestion,
  scoreRemark,
} from "./alfred";

const summary = (over: Partial<SpaceSummary>): SpaceSummary => ({
  id: "c1",
  kind: "course",
  name: "Cloud Computing",
  documents: 0,
  sets: 0,
  created_at: "2026-11-21T10:00:00Z",
  ...over,
});

const doc = (status: DocumentOut["status"], name = "Deck.pptx"): DocumentOut =>
  ({ id: name, name, status }) as DocumentOut;

const course = (documents: DocumentOut[], sets = 0): SpaceDetail =>
  ({ id: "c1", name: "Cloud Computing", documents, sets: Array(sets).fill({}) }) as SpaceDetail;

test("greeting follows the time of day", () => {
  expect(greeting(8)).toBe("Good morning");
  expect(greeting(14)).toBe("Good afternoon");
  expect(greeting(21)).toBe("Good evening");
  expect(greeting(2)).toBe("Good evening");
});

test("home: no courses, then empty, then files, then practice", () => {
  expect(homeSuggestion([]).action).toBeUndefined();

  const empty = homeSuggestion([summary({})]);
  expect(empty.action).toEqual({ label: "Open Cloud Computing", to: "/courses/c1" });

  const files = homeSuggestion([summary({ documents: 2 })]);
  expect(files.line).toContain("2 documents and no practice yet");
  expect(files.action?.to).toBe("/courses/c1/new");

  const practiced = homeSuggestion([summary({ id: "a" }), summary({ id: "b", sets: 1 })]);
  expect(practiced.action?.to).toBe("/courses/b");
});

test("course: says what it is reading, and only offers a set when a file is ready", () => {
  expect(courseSuggestion(course([])).action).toBeUndefined();
  expect(courseSuggestion(course([doc("parsing", "Week 3.pdf")])).line).toBe(
    "I'm reading Week 3.pdf. This page updates when I'm done.",
  );
  expect(courseSuggestion(course([doc("failed")])).action).toBeUndefined();

  const first = courseSuggestion(course([doc("ready")]));
  expect(first.line).toBe("I've read 1 document. Ready for a first practice set?");
  expect(first.action?.to).toBe("/courses/c1/new");
  expect(courseSuggestion(course([doc("ready")], 2)).line).toBe("Ready for another round?");
});

test("score remarks", () => {
  expect(scoreRemark(10, 10)).toMatch(/^Every one right/);
  expect(scoreRemark(8, 10)).toMatch(/^Strong/);
  expect(scoreRemark(5, 10)).toMatch(/^Solid/);
  expect(scoreRemark(2, 10)).toMatch(/^Let's go over/);
  expect(scoreRemark(0, 0)).toBe("Nothing was graded.");
});

test("about you: invites an import, follows it, then says what was read", () => {
  const about = (over: Partial<SpaceDetail>): SpaceDetail =>
    ({ id: "p1", documents: [], imports: [], ...over }) as SpaceDetail;
  const fetching = { status: "fetching", source: "https://sam.example" } as ImportOut;

  expect(aboutYouSuggestion(undefined).line).toMatch(/^Point me at your website/);
  expect(aboutYouSuggestion(about({ imports: [fetching] })).line).toBe(
    "I'm fetching https://sam.example. This page updates as I go.",
  );
  expect(aboutYouSuggestion(about({ documents: [doc("queued"), doc("parsing")] })).line).toBe(
    "I'm reading 2 documents about you.",
  );
  expect(aboutYouSuggestion(about({ documents: [doc("ready"), doc("failed")] })).line).toMatch(
    /^I've read 1 document about you/,
  );
  expect(aboutYouSuggestion(about({ documents: [doc("failed")] })).line).toMatch(/couldn't read/);
});
