// The web worker that runs Python. Pyodide (CPython compiled to WebAssembly) comes from its
// CDN the first time, then from the browser's cache. Code runs here, never on Alfred's server.
import harness from "./harness.py?raw";

import type { FromWorker, Job } from "./runner";

export const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

type PyCallable = (...args: unknown[]) => unknown;
type Pyodide = {
  runPython: (code: string) => unknown;
  globals: { get: (name: string) => PyCallable };
};

const send = (message: FromWorker) => self.postMessage(message);

async function start(): Promise<PyCallable> {
  const module = (await import(/* @vite-ignore */ `${PYODIDE_URL}pyodide.mjs`)) as {
    loadPyodide: (options: { indexURL: string }) => Promise<Pyodide>;
  };
  const pyodide = await module.loadPyodide({ indexURL: PYODIDE_URL });
  pyodide.runPython(harness);
  return pyodide.globals.get("run");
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

self.onmessage = async ({ data }: MessageEvent<Job & { id: number; cases: string }>) => {
  const run = await loading;
  let report;
  try {
    report = JSON.parse(run(data.code, data.function, data.cases, data.compare) as string);
  } catch (error) {
    // The harness catches the candidate's errors; this is anything it couldn't.
    report = { error: error instanceof Error ? error.message : String(error), results: [] };
  }
  send({ type: "result", id: data.id, report });
};
