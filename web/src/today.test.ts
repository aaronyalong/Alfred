import type { Step, TrackProgress } from "./api/client";
import {
  cardTitle,
  costNote,
  dayStart,
  describeStrength,
  describeTrack,
  dueNote,
  headline,
  pulse,
  progressLines,
  ringArcs,
  shares,
  shortLabel,
  sideSteps,
  startLine,
  startsMix,
  weekDays,
  totals,
} from "./today";

const step = (fields: Partial<Step>): Step => ({
  kind: "mix",
  title: "A mixed set in System design",
  reason: "3 questions you missed last time come back first.",
  space_id: "t1",
  target_id: null,
  problem_id: null,
  preview: null,
  uses_credit: false,
  done_today: false,
  ...fields,
});

const track: TrackProgress = {
  id: "t1",
  name: "SWE fundamentals",
  topics: 7,
  questions: 56,
  answered: 20,
  right: 15,
  due: 0,
  coding: 10,
  coding_solved: 3,
  mock_problems: 0,
  mocks_done: 0,
};

test("the day begins at local midnight", () => {
  const start = new Date(dayStart(new Date(2026, 11, 17, 15, 30)));
  expect([start.getDate(), start.getHours(), start.getMinutes()]).toEqual([17, 0, 0]);
});

test("Alfred's bubble follows what is done", () => {
  const quiz = step({});
  const mock = step({
    kind: "mock",
    title: "A mock interview: A URL shortener",
    uses_credit: true,
  });
  expect(headline([], 9)).toBe("Good morning.");
  expect(startLine([])).toEqual({ lead: "There's nothing to practise yet.", focus: "", rest: "" });

  expect(headline([quiz, mock], 20)).toBe("Good evening. Ready for today's practice?");
  expect(startLine([quiz, mock])).toEqual({
    lead: "First up: ",
    focus: "A mixed set in System design",
    rest: ". 3 questions you missed last time come back first. Then: A mock interview: A URL shortener.",
  });

  const done = step({ done_today: true });
  expect(headline([done, mock], 14)).toBe("Good afternoon. 1 down, 1 to go.");
  expect(startLine([done, mock])).toEqual({
    lead: "Next up: ",
    focus: "A mock interview: A URL shortener",
    rest: ". 3 questions you missed last time come back first.",
  });
  expect(headline([done], 20)).toBe("Good evening. That's today done.");
  expect(startLine([done]).lead).toMatch(/Anything more is a bonus/);
});

test("steps as buttons and cards", () => {
  const topic = step({ kind: "topic", title: "Start AI engineering: How LLMs work" });
  const coding = step({ kind: "coding", title: "Two gifts on a budget" });
  const mock = step({ kind: "mock", title: "A mock interview: A URL shortener" });
  expect(shortLabel(step({}))).toBe("Start the mixed set");
  expect(shortLabel(step({ title: "A refresher in System design" }))).toBe("Start the refresher");
  expect(shortLabel(topic)).toBe("Start How LLMs work");
  expect(shortLabel(mock)).toBe("Start the mock interview");
  expect(cardTitle(mock)).toBe("A URL shortener");
  expect(cardTitle(topic)).toBe("How LLMs work");
  expect(cardTitle(coding)).toBe("Two gifts on a budget");

  // The questions get a card only when the side would be nearly bare.
  expect(sideSteps([topic, coding])).toEqual([topic, coding]);
  expect(sideSteps([topic, coding, mock])).toEqual([coding, mock]);
});

test("the ring, the activity bars and the week", () => {
  const other = { ...track, id: "t2", questions: 44, answered: 10, right: 10 };
  expect(ringArcs([track, other], 200)).toEqual([
    { color: "var(--brand)", length: 30, offset: 0 },
    { color: "var(--lilac)", length: 20, offset: 30 },
  ]);
  expect(ringArcs([], 200)).toEqual([]);
  expect(totals([track, other])).toEqual({ questions: 100, answered: 30, right: 25 });
  expect(pulse([0, 0, 4])).toEqual([0, 0, 1]);
  expect(pulse([0, 2, 4])[1]).toBeCloseTo(0.65);
  expect(pulse(Array.from({ length: 40 }, () => 0))).toHaveLength(30);
  // Thursday 17 December 2026: the week ends on today.
  const week = weekDays([5, 0, 0, 0, 0, 0, 1, 0, 3], new Date(2026, 11, 17, 21));
  expect(week.map((d) => d.letter).join("")).toBe("FSSMTWT");
  expect(week.map((d) => d.practised)).toEqual([false, false, false, false, true, false, true]);
  expect(week.map((d) => d.today)).toEqual([false, false, false, false, false, false, true]);
});

test("a step says what it costs", () => {
  expect(costNote(step({}))).toBe("free");
  expect(costNote(step({ kind: "mock", uses_credit: true }))).toBe(
    "API credit: under 1¢ an interview",
  );
  expect(costNote(step({ kind: "round", uses_credit: true }))).toBe(
    "API credit: under 1¢ an answer",
  );
});

test("progress in words and in bar widths", () => {
  expect(shares(15, 20, 60)).toEqual({ right: 25, wrong: (5 / 60) * 100 });
  expect(shares(0, 0, 0)).toEqual({ right: 0, wrong: 0 });
  const strength = { document_id: "d1", questions: 9, answered: 0, right: 0, due: 0 };
  expect(describeStrength(strength)).toBeNull();
  expect(describeStrength({ ...strength, answered: 7, right: 5 })).toBe(
    "5 of 9 right · 2 to win back",
  );
  expect(describeStrength({ ...strength, answered: 9, right: 9 })).toBe("9 of 9 right");

  expect(describeTrack(track)).toBe("7 topics · 10 coding problems");
  expect(progressLines(track)).toEqual(["15 of 56 questions right", "3 of 10 problems solved"]);
  expect(progressLines({ ...track, coding: 0, mock_problems: 4, mocks_done: 1 })).toEqual([
    "15 of 56 questions right",
    "1 mock interview done",
  ]);
});

test("what is due for review is counted apart from what was missed", () => {
  const strength = { document_id: "d1", questions: 9, answered: 7, right: 5, due: 2 };
  expect(describeStrength(strength)).toBe("5 of 9 right · 2 to win back");
  expect(describeStrength({ ...strength, due: 5 })).toBe(
    "5 of 9 right · 2 to win back · 3 due again",
  );
  expect(describeStrength({ ...strength, right: 7, due: 1 })).toBe("7 of 9 right · 1 due again");

  expect(dueNote(0)).toBe("");
  expect(dueNote(6)).toBe("6 due · ");
  expect(progressLines({ ...track, due: 4 })).toContain("4 questions due for review");
});

test("a course's review is a mixed set under another name", () => {
  const course = step({ kind: "course", title: "Review Cloud Computing" });
  expect(startsMix(course)).toBe(true);
  expect(startsMix(step({}))).toBe(true);
  expect(startsMix(step({ kind: "coding" }))).toBe(false);
  expect(shortLabel(course)).toBe("Review the course");
  // Like the other question steps, it leaves the side cards to the coding and the mock.
  const steps = [course, step({ kind: "coding" }), step({ kind: "mock" })];
  expect(sideSteps(steps).map((s) => s.kind)).toEqual(["coding", "mock"]);
});
