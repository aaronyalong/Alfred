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
