// A fake API for page tests: `fetch` is replaced for the duration of each test.
import { afterEach, vi } from "vitest";

type Handler = (request: Request) => unknown | Promise<unknown>;

/** Answers API calls from a table of "METHOD /path" handlers, and records the requests.
 * A handler returns the response body as data, or a whole Response (for an error). */
export function serve(routes: Record<string, Handler>) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const key = `${request.method} ${new URL(request.url).pathname}`;
    calls.push(key);
    const handler = routes[key];
    if (!handler) return new Response(JSON.stringify({ detail: "Not found." }), { status: 404 });
    const body = await handler(request);
    if (body instanceof Response) return body;
    return new Response(body === undefined ? null : JSON.stringify(body), {
      status: body === undefined ? 204 : 200,
      headers: { "content-type": "application/json" },
    });
  });
  return calls;
}

afterEach(() => vi.unstubAllGlobals());
