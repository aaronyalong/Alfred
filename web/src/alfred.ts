// What Alfred says, worked out from data the app already has. No React in here, so it can be
// tested directly. Alfred only says what is true now: no made-up streaks or due counts.
import type { CourseDetail, CourseSummary } from "./api/client";
import { plural } from "./quiz";

export interface Suggestion {
  /** One or two sentences in Alfred's voice. */
  line: string;
  /** The one thing to do next, if there is one. */
  action?: { label: string; to: string };
}

export function greeting(hour: number): string {
  if (hour >= 5 && hour < 12) return "Good morning";
  if (hour >= 12 && hour < 18) return "Good afternoon";
  return "Good evening";
}

/** The home page: where to go next across all courses. */
export function homeSuggestion(courses: CourseSummary[]): Suggestion {
  if (courses.length === 0) {
    return {
      line: "I turn your course files into practice questions, each tied to the page it came from. Create a course to start.",
    };
  }
  const practiced = courses.find((c) => c.sets > 0);
  if (practiced) {
    return {
      line: `Pick up ${practiced.name} where you left off, or start something new.`,
      action: { label: `Continue ${practiced.name}`, to: `/courses/${practiced.id}` },
    };
  }
  const withFiles = courses.find((c) => c.documents > 0);
  if (withFiles) {
    return {
      line: `${withFiles.name} has ${plural(withFiles.documents, "document")} and no practice yet. Want a first set?`,
      action: { label: "Make a practice set", to: `/courses/${withFiles.id}/new` },
    };
  }
  const first = courses[0]!;
  return {
    line: `Upload slides, PDFs or Word files to ${first.name} and I'll read them, diagrams included.`,
    action: { label: `Open ${first.name}`, to: `/courses/${first.id}` },
  };
}

/** The course page: what Alfred is doing with this course, or what to do next. */
export function courseSuggestion(course: CourseDetail): Suggestion {
  const reading = course.documents.find((d) => d.status === "queued" || d.status === "parsing");
  if (reading) {
    return { line: `I'm reading ${reading.name}. This page updates when I'm done.` };
  }
  const ready = course.documents.filter((d) => d.status === "ready");
  if (ready.length === 0) {
    return {
      line:
        course.documents.length === 0
          ? "Drop in your slides, PDFs or Word files. I'll read them, diagrams included."
          : "I couldn't read the files here yet. Try uploading them again, or another copy.",
    };
  }
  const newSet = { label: "New practice set", to: `/courses/${course.id}/new` };
  if (course.sets.length === 0) {
    return {
      line: `I've read ${plural(ready.length, "document")}. Ready for a first practice set?`,
      action: newSet,
    };
  }
  return { line: "Ready for another round?", action: newSet };
}

/** A word on a finished set, by its score. */
export function scoreRemark(correct: number, total: number): string {
  if (total === 0) return "Nothing was graded.";
  const share = correct / total;
  if (share === 1) return "Every one right. Try a harder set, or a new topic.";
  if (share >= 0.8) return "Strong set. Have a look at the ones you missed.";
  if (share >= 0.5) return "Solid start. The misses below are worth a second look.";
  return "Let's go over these together. Each one shows where the answer came from.";
}
