import type { MockDetail } from "./api/client";
import { describeMock, moveOnText, nextStage, replyFailed, stageClass } from "./mock";

const base: MockDetail = {
  id: "m1",
  problem_id: "url-shortener",
  title: "A URL shortener",
  status: "waiting",
  stage: "api",
  answers: 3,
  overall: null,
  created_at: "2026-12-16T10:00:00Z",
  space_id: "t1",
  space_name: "System design",
  error: null,
  cost_usd: 0.004,
  turns: [{ role: "interviewer", stage: "requirements", text: "Let's design it." }],
  scorecard: null,
};

test("stages before the current one are done, the rest still to come", () => {
  expect(stageClass("estimates", "api")).toBe("segment right");
  expect(stageClass("api", "api")).toBe("segment current");
  expect(stageClass("tradeoffs", "api")).toBe("segment");
});

test("moving on names the next stage, and the last stage wraps up", () => {
  expect(nextStage("data_model")).toBe("high_level");
  expect(nextStage("tradeoffs")).toBeNull();
  expect(moveOnText("data_model")).toBe("I'd like to move on to the high-level design.");
  expect(moveOnText("tradeoffs")).toBe("I think that covers it. Let's wrap up.");
});

test("a reply failed when the candidate's message is the last one", () => {
  expect(replyFailed(base)).toBe(false);
  const failed = {
    ...base,
    turns: [...base.turns, { role: "candidate", stage: "api", text: "Hi" }],
  };
  expect(replyFailed(failed as MockDetail)).toBe(true);
  expect(replyFailed({ ...(failed as MockDetail), status: "thinking" })).toBe(false);
});

test("an interview is described by its rating once scored, or by how far it got", () => {
  expect(describeMock(base)).toBe("Stage 3 of 7 · API · 3 answers");
  expect(describeMock({ ...base, overall: "solid" })).toBe("Solid, with gaps · 3 answers");
});
