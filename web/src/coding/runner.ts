// Runs the candidate's Python in their own browser: Pyodide in a web worker, so a slow or
// endless loop never freezes the page, and stopping it is just ending the worker.

export type CaseResult = {
  passed: boolean;
  got: string | null; // repr() of what the function returned
  error: string | null; // the traceback, if it raised
  stdout: string;
};

export type Report = {
  error: string | null; // the code didn't load: a syntax error, or no such function
  results: CaseResult[];
  timedOut?: boolean;
};

/** Which arguments, and whether the result, are linked lists or trees: lists in the cases,
 * nodes in the call. */
export type Shapes = { params: string[]; returns: string };

export type Job = {
  code: string;
  function: string;
  cases: unknown[];
  compare: string;
  shapes?: Shapes;
};

/** The speed test: one large input, made by the problem's `make` and answered by its
 * reference `solution`, both run in the worker. */
export type SpeedJob = {
  code: string;
  function: string;
  solution: string;
  make: string;
  compare: string;
  shapes?: Shapes;
};

export type SpeedReport = {
  error: string | null; // the code didn't load, or raised on the large input
  passed: boolean;
  seconds: number | null; // how long the candidate's call took
  got?: string;
  expected?: string;
  timedOut?: boolean;
};

/** Messages from the worker. */
export type FromWorker =
  | { type: "ready" }
  | { type: "loadFailed"; message: string }
  // `crashed`: Python itself went down while running the code, and has to be loaded again.
  | { type: "result"; id: number; report: Report | SpeedReport; crashed?: boolean };

/** For the code to run, once Python is loaded. Loading isn't counted: it can take a while
 * on a slow connection, the first time. */
export const TIME_LIMIT_MS = 5000;

/** For the speed test: making the input, the reference's run and the candidate's. The
 * reference needs a small fraction of it. */
export const SPEED_LIMIT_MS = 5000;

export class Runner {
  private worker: Worker | null = null;
  private ready: Promise<void> | null = null;
  private nextId = 0;
  private pending = new Map<number, (report: Report | SpeedReport) => void>();
  private isReady = false;

  constructor(private readonly start: () => Worker) {}

  /** Python is loaded: a run starts at once. */
  get loaded(): boolean {
    return this.isReady;
  }

  /** Starts loading Python, if it isn't already; resolves when it can run code. */
  load(): Promise<void> {
    if (this.ready) return this.ready;
    const worker = this.start();
    this.worker = worker;
    this.ready = new Promise((resolve, reject) => {
      worker.onmessage = ({ data }: MessageEvent<FromWorker>) => {
        if (data.type === "ready") {
          this.isReady = true;
          resolve();
        } else if (data.type === "loadFailed") {
          this.reset();
          reject(new Error(data.message));
        } else {
          this.pending.get(data.id)?.(data.report);
          this.pending.delete(data.id);
          if (data.crashed) this.reset();
        }
      };
      worker.onerror = (event) => {
        event.preventDefault();
        this.reset();
        reject(new Error("Python couldn't start in this browser."));
      };
    });
    return this.ready;
  }

  run(job: Job, limitMs = TIME_LIMIT_MS): Promise<Report> {
    const message = { kind: "run", ...job, cases: JSON.stringify(job.cases) };
    return this.post<Report>(message, limitMs, { error: null, results: [], timedOut: true });
  }

  speed(job: SpeedJob, limitMs = SPEED_LIMIT_MS): Promise<SpeedReport> {
    const stopped = { error: null, passed: false, seconds: null, timedOut: true };
    return this.post<SpeedReport>({ kind: "speed", ...job }, limitMs, stopped);
  }

  /** Sends a job and waits for its report, or gives `stopped` if it runs past the limit. */
  private async post<T extends Report | SpeedReport>(
    message: Record<string, unknown>,
    limitMs: number,
    stopped: T,
  ): Promise<T> {
    await this.load();
    const worker = this.worker!;
    const id = this.nextId++;
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        // The only way to stop Python mid-loop. The next run loads it again.
        this.pending.delete(id);
        this.reset();
        resolve(stopped);
      }, limitMs);
      this.pending.set(id, (report) => {
        clearTimeout(timer);
        resolve(report as T);
      });
      worker.postMessage({ id, ...message });
    });
  }

  private reset() {
    this.worker?.terminate();
    this.worker = null;
    this.ready = null;
    this.isReady = false;
  }
}

export const runner = new Runner(
  () => new Worker(new URL("./worker.ts", import.meta.url), { type: "module" }),
);
