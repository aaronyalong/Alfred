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

export type Job = { code: string; function: string; cases: unknown[]; compare: string };

/** Messages from the worker. */
export type FromWorker =
  | { type: "ready" }
  | { type: "loadFailed"; message: string }
  | { type: "result"; id: number; report: Report };

/** For the code to run, once Python is loaded. Loading isn't counted: it can take a while
 * on a slow connection, the first time. */
export const TIME_LIMIT_MS = 5000;

export class Runner {
  private worker: Worker | null = null;
  private ready: Promise<void> | null = null;
  private nextId = 0;
  private pending = new Map<number, (report: Report) => void>();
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

  async run(job: Job, limitMs = TIME_LIMIT_MS): Promise<Report> {
    await this.load();
    const worker = this.worker!;
    const id = this.nextId++;
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        // The only way to stop Python mid-loop. The next run loads it again.
        this.pending.delete(id);
        this.reset();
        resolve({ error: null, results: [], timedOut: true });
      }, limitMs);
      this.pending.set(id, (report) => {
        clearTimeout(timer);
        resolve(report);
      });
      worker.postMessage({ id, ...job, cases: JSON.stringify(job.cases) });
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
