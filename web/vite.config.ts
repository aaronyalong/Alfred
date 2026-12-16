/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    // The API runs separately (`uv run alfred serve`); the dev server forwards to it.
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  // Module workers: the Python runner (src/coding/worker.ts) imports Pyodide at run time.
  worker: { format: "es" },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["src/test-setup.ts"],
  },
});
