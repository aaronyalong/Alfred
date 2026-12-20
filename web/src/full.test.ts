import type { FullReport, PartResult } from "./api/client";
import {
  clock,
  currentPart,
  describeInterview,
  partPath,
  partState,
  secondsLeft,
  spokenClock,
  totalMinutes,
} from "./full";
import { pageTitle } from "./title";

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

const report = (fields: Partial<FullReport>): FullReport => ({
  id: "f1",
  status: "under_way",
  created_at: "2026-12-19T10:00:00Z",
  current: 0,
  parts: [part({}), part({ kind: "design", label: "System design", target_id: null })],
  pending: false,
  focus_next: null,
  ...fields,
});

test("each part is done on its own page, once it has one", () => {
  expect(partPath(part({}))).toBe("/coding/c1");
  expect(partPath(part({ kind: "design", target_id: "m1" }))).toBe("/mock/m1");
  expect(partPath(part({ kind: "behavioral", target_id: "s1" }))).toBe("/sets/s1");
  expect(partPath(part({ kind: "design", target_id: null }))).toBeNull();
});

test("the part under way and its number", () => {
  expect(currentPart(report({ current: 1 }))).toMatchObject({ number: 2 });
  expect(currentPart(report({ current: null, status: "done" }))).toBeNull();
});

test("the clock counts down, then counts how far over", () => {
  const started = part({ started_at: "2026-12-19T10:00:00Z" });
  expect(secondsLeft(part({}), new Date("2026-12-19T10:00:00Z"))).toBe(1500);
  expect(secondsLeft(started, new Date("2026-12-19T10:06:55Z"))).toBe(1085);
  expect(secondsLeft(started, new Date("2026-12-19T10:27:10Z"))).toBe(-130);

  expect(clock(1085)).toBe("18:05");
  expect(clock(9)).toBe("0:09");
  expect(clock(-130)).toBe("2:10 over");

  expect(spokenClock(1085)).toBe("18 minutes left");
  expect(spokenClock(60)).toBe("1 minute left");
  expect(spokenClock(30)).toBe("Under a minute left");
  expect(spokenClock(-20)).toBe("Time is up");
  expect(spokenClock(-130)).toBe("2 minutes over");
});

test("a part is not reached, under way or done", () => {
  expect(partState(part({}))).toBe("not_reached");
  expect(partState(part({ started_at: "2026-12-19T10:00:00Z" }))).toBe("under_way");
  expect(
    partState(part({ started_at: "2026-12-19T10:00:00Z", ended_at: "2026-12-19T10:20:00Z" })),
  ).toBe("done");
  expect(totalMinutes(report({}).parts)).toBe(50);
});

test("an interview in the list says how each part went", () => {
  expect(describeInterview(report({}))).toMatch(/ · under way$/);
  const done = report({
    status: "done",
    parts: [
      part({ rating: "strong" }),
      part({ kind: "design", label: "System design", rating: "needs_work" }),
    ],
  });
  expect(describeInterview(done)).toMatch(/ · Coding: strong · System design: needs work$/);
  expect(describeInterview(report({ status: "done" }))).toMatch(/ · nothing rated$/);
});

test("the tab's title names the page", () => {
  expect(pageTitle("Coding: Two gifts on a budget")).toBe("Coding: Two gifts on a budget · Alfred");
  expect(pageTitle(null)).toBe("Alfred");
});
