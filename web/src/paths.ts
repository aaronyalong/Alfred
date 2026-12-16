import type { SpaceKind } from "./api/client";

/** The page of a study space. Each kind has its own pages; "About you" has one space, so its
 * address needs no id. */
export function spacePath(kind: SpaceKind, id: string): string {
  switch (kind) {
    case "course":
      return `/courses/${id}`;
    case "personal":
      return "/about-you";
  }
}
