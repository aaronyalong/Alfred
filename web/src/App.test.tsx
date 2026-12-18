import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

import { App } from "./App";
import { serve } from "./test-api";

function renderApp(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const routes = {
  "GET /api/today": () => ({ steps: [], tracks: [] }),
  "GET /api/spaces": () => [],
};

test("Today is the home page, and courses have their own", async () => {
  const user = userEvent.setup();
  serve(routes);
  renderApp("/");

  expect(await screen.findByRole("heading", { name: "Today" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");

  await user.click(screen.getByRole("link", { name: "Courses" }));
  expect(await screen.findByRole("button", { name: "+ New course" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Courses" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Today" })).not.toHaveAttribute("aria-current");
});

test("the old Today address still works", async () => {
  serve(routes);
  renderApp("/today");
  expect(await screen.findByRole("heading", { name: "Today" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Today" })).toHaveAttribute("aria-current", "page");
});
