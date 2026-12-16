import type { SpaceKind } from "./api/client";

/** The page of a study space. Each kind has its own pages; "About you" has one space, so its
 * address needs no id. */
export function spacePath(kind: SpaceKind, id: string): string {
  switch (kind) {
    case "course":
      return `/courses/${id}`;
    case "personal":
      return "/about-you";
    case "drills":
      return `/drills/${id}`;
  }
}

/** Where a new practice set is started: a course has a form; About you and a drill track
 * start them from their own page. */
export function newSetPath(kind: SpaceKind, id: string): string {
  return kind === "course" ? `/courses/${id}/new` : spacePath(kind, id);
}
