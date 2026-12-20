// The browser tab's title, set by each page: "Coding: Double it · Alfred".
import { useEffect } from "react";

const APP = "Alfred";

export function pageTitle(page: string | null | undefined): string {
  return page ? `${page} · ${APP}` : APP;
}

/** Sets the tab's title while the page is shown. Pass null while its name is loading. */
export function useTitle(page: string | null | undefined): void {
  useEffect(() => {
    document.title = pageTitle(page);
  }, [page]);
}
