import { type FromWorker, Runner } from "./runner";

class FakeWorker {
  onmessage: ((event: { data: FromWorker }) => void) | null = null;
  onerror: ((event: { preventDefault: () => void }) => void) | null = null;
  posted: Record<string, unknown>[] = [];
  terminated = false;
  postMessage(message: Record<string, unknown>) {
    this.posted.push(message);
  }
  terminate() {
    this.terminated = true;
  }
  send(data: FromWorker) {
    this.onmessage?.({ data });
  }
}

function make() {
  const workers: FakeWorker[] = [];
  const runner = new Runner(() => {
    const worker = new FakeWorker();
    workers.push(worker);
    return worker as unknown as Worker;
  });
  return { runner, workers };
}

const JOB = {
  code: "def f(): ...",
  function: "f",
  cases: [{ args: [], expected: 1 }],
  compare: "exact",
};
const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

test("code runs once Python is ready, and the report comes back", async () => {
  const { runner, workers } = make();
  const result = runner.run(JOB);
  expect(runner.loaded).toBe(false);
  workers[0]!.send({ type: "ready" });
  await flush();
  expect(runner.loaded).toBe(true);

  const sent = workers[0]!.posted[0]!;
  expect(sent.kind).toBe("run");
  expect(sent.cases).toBe(JSON.stringify(JOB.cases));
  const report = { error: null, results: [{ passed: true, got: "1", error: null, stdout: "" }] };
  workers[0]!.send({ type: "result", id: sent.id as number, report });
  expect(await result).toEqual(report);
});

test("code that runs too long is stopped, and Python loads again for the next run", async () => {
  vi.useFakeTimers();
  try {
    const { runner, workers } = make();
    const result = runner.run(JOB, 1000);
    workers[0]!.send({ type: "ready" });
    await vi.advanceTimersByTimeAsync(1000);
    expect(await result).toEqual({ error: null, results: [], timedOut: true });
    expect(workers[0]!.terminated).toBe(true);
    expect(runner.loaded).toBe(false);

    void runner.run(JOB);
    expect(workers).toHaveLength(2);
  } finally {
    vi.useRealTimers();
  }
});

test("a failed load is reported, and the next run tries again", async () => {
  const { runner, workers } = make();
  const loading = runner.load();
  workers[0]!.send({ type: "loadFailed", message: "Python couldn't load (offline)." });
  await expect(loading).rejects.toThrow("Python couldn't load (offline).");
  void runner.load();
  expect(workers).toHaveLength(2);
});

test("the speed test is its own kind of job, stopped at its own limit", async () => {
  vi.useFakeTimers();
  try {
    const { runner, workers } = make();
    const job = { code: "c", function: "f", solution: "s", make: "m", compare: "exact" };
    const fast = runner.speed(job, 1000);
    workers[0]!.send({ type: "ready" });
    await vi.advanceTimersByTimeAsync(0);
    const sent = workers[0]!.posted[0]!;
    expect(sent).toMatchObject({ kind: "speed", solution: "s", make: "m" });
    const report = { error: null, passed: true, seconds: 0.1 };
    workers[0]!.send({ type: "result", id: sent.id as number, report });
    expect(await fast).toEqual(report);

    const slow = runner.speed(job, 1000);
    await vi.advanceTimersByTimeAsync(1000);
    expect(await slow).toEqual({ error: null, passed: false, seconds: null, timedOut: true });
    expect(workers[0]!.terminated).toBe(true);
  } finally {
    vi.useRealTimers();
  }
});

test("when Python itself crashes, the report comes back and the next run loads it again", async () => {
  const { runner, workers } = make();
  const result = runner.run(JOB);
  workers[0]!.send({ type: "ready" });
  await flush();
  const report = { error: "Python ran out of stack space.", results: [] };
  workers[0]!.send({ type: "result", id: 0, report, crashed: true });
  expect(await result).toEqual(report);
  expect(workers[0]!.terminated).toBe(true);
  expect(runner.loaded).toBe(false);

  void runner.run(JOB);
  expect(workers).toHaveLength(2);
});
