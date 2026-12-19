// The web worker that runs Python. Pyodide (CPython compiled to WebAssembly) comes from its
// CDN the first time, then from the browser's cache. Code runs here, never on Alfred's server.
import harness from "./harness.py?raw";

import type { FromWorker, Job, SpeedJob } from "./runner";

export const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

type PyCallable = (...args: unknown[]) => unknown;
type Pyodide = {
  runPython: (code: string) => unknown;
  globals: { get: (name: string) => PyCallable };
};

const send = (message: FromWorker) => self.postMessage(message);

async function start(): Promise<{ run: PyCallable; speed: PyCallable }> {
  const module = (await import(/* @vite-ignore */ `${PYODIDE_URL}pyodide.mjs`)) as {
    loadPyodide: (options: { indexURL: string }) => Promise<Pyodide>;
  };
  const pyodide = await module.loadPyodide({ indexURL: PYODIDE_URL });
  pyodide.runPython(harness);
  return { run: pyodide.globals.get("run"), speed: pyodide.globals.get("speed") };
}

const loading = start();
loading.then(
  () => send({ type: "ready" }),
  (error: unknown) =>
    send({
      type: "loadFailed",
      message: `Python couldn't load (${error instanceof Error ? error.message : String(error)}). Check your connection and try again.`,
    }),
);

type Message = { id: number } & (
  ({ kind: "run" } & Omit<Job, "cases"> & { cases: string }) | ({ kind: "speed" } & SpeedJob)
);

self.onmessage = async ({ data }: MessageEvent<Message>) => {
  const python = await loading;
  const shapes = JSON.stringify(data.shapes ?? {});
  let report;
  let crashed = false;
  try {
    const text =
      data.kind === "speed"
        ? python.speed(data.code, data.function, data.solution, data.make, data.compare, shapes)
        : python.run(data.code, data.function, data.cases, data.compare, shapes);
    report = JSON.parse(text as string);
  } catch (error) {
    // The harness catches the candidate's errors. This is one it couldn't: Python itself
    // went down, nearly always from running out of stack. It can't be used again.
    crashed = true;
    report = { error: crashMessage(error), results: [], passed: false, seconds: null };
  }
  send({ type: "result", id: data.id, report, crashed });
};

function crashMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error);
  // Chrome's and Firefox's words for a stack overflow.
  if (/call stack|too much recursion/i.test(message)) {
    return "Python ran out of stack space. That nearly always means recursion went too deep for the input. In the browser there is room for less of it than on your machine: a few hundred calls when the function is wrapped in lru_cache. Use a loop or a table instead.";
  }
  return `Python stopped unexpectedly (${message}).`;
}
