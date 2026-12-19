import {
  followUpsOn,
  lengthNote,
  rememberFollowUps,
  replyNote,
  roundRemark,
  segmentClass,
} from "./interview";

test("an answer's length is measured against a minute spoken", () => {
  expect(lengthNote("")).toBe("0 words · say more: about a minute spoken");
  expect(lengthNote("word ".repeat(150))).toBe("150 words · about a minute spoken");
  expect(lengthNote("word ".repeat(300))).toMatch(/^300 words · long/);
});

test("progress shows each answered question's rating", () => {
  expect(segmentClass("strong", false)).toBe("segment right");
  expect(segmentClass("solid", false)).toBe("segment solid");
  expect(segmentClass("needs_work", true)).toBe("segment wrong");
  expect(segmentClass("skipped", false)).toBe("segment skipped");
  expect(segmentClass(undefined, true)).toBe("segment current");
  expect(segmentClass(undefined, false)).toBe("segment");
});

test("the round ends with a summary of the ratings", () => {
  expect(roundRemark(["strong", "solid", "needs_work", "skipped"])).toBe(
    "1 strong, 1 solid, 1 to work on. Work on the gaps, then answer those questions again out loud.",
  );
  expect(roundRemark(["strong", "strong"])).toBe(
    "All 2 answers strong. Try a new round to go deeper.",
  );
  expect(roundRemark(["skipped"])).toMatch(/^You skipped every question/);
});

test("follow-ups are on until switched off, and a reply is only remarked on when long", () => {
  localStorage.clear();
  expect(followUpsOn()).toBe(true);
  rememberFollowUps(false);
  expect(followUpsOn()).toBe(false);
  rememberFollowUps(true);
  expect(followUpsOn()).toBe(true);

  expect(replyNote("")).toBe("0 words");
  expect(replyNote("The alert loop.")).toBe("3 words");
  expect(replyNote("word ".repeat(181))).toBe("181 words · long for a follow-up");
});
