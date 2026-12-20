import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import type { SpaceSummary } from "../api/client";
import { useCreateSpace, useSpaces } from "../api/hooks";
import { greeting, homeSuggestion } from "../alfred";
import { AlfredCore } from "../components/Alfred";
import { ErrorNote, Loading } from "../components/Status";
import { plural } from "../quiz";
import { useTitle } from "../title";

/** Courses: Alfred in the middle, saying what to do next, then the courses. */
export function CoursesPage() {
  const courses = useSpaces("course");
  useTitle("Courses");
  const [adding, setAdding] = useState(false);
  const suggestion = courses.data ? homeSuggestion(courses.data) : null;

  return (
    <div className="stack" style={{ gap: 40 }}>
      <section className="hero">
        <div className="status-line">
          <span className="status-dot" aria-hidden="true" />
          ALFRED · READY
        </div>
        <AlfredCore />
        <div className="bubble">
          <h1>{greeting(new Date().getHours())}.</h1>
          {suggestion && <p>{suggestion.line}</p>}
        </div>
        <div className="hero-actions">
          {suggestion?.action && (
            <Link to={suggestion.action.to} className="button button-primary">
              {suggestion.action.label}
            </Link>
          )}
          {!adding && (
            <button
              type="button"
              className={suggestion?.action ? "button" : "button button-primary"}
              onClick={() => setAdding(true)}
            >
              + New course
            </button>
          )}
        </div>
      </section>

      {adding && <NewCourseForm onCancel={() => setAdding(false)} />}

      {!courses.data ? (
        <Loading error={courses.error} />
      ) : (
        courses.data.length > 0 && (
          <section className="stack-tight">
            <h2>Your courses</h2>
            <div className="course-grid">
              {courses.data.map((course) => (
                <Link key={course.id} to={`/courses/${course.id}`} className="card course-card">
                  <span className="course-name">{course.name}</span>
                  <span className="course-meta">{describe(course)}</span>
                </Link>
              ))}
            </div>
          </section>
        )
      )}
    </div>
  );
}

function describe(course: SpaceSummary): string {
  if (course.documents === 0) return "no documents yet";
  const sets = course.sets === 0 ? "no practice yet" : plural(course.sets, "practice set");
  return `${plural(course.documents, "document")} · ${sets}`;
}

function NewCourseForm({ onCancel }: { onCancel: () => void }) {
  const [name, setName] = useState("");
  const create = useCreateSpace("course");
  const navigate = useNavigate();

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate(name, { onSuccess: (course) => navigate(`/courses/${course.id}`) });
  }

  return (
    <form
      className="card card-pad stack-tight narrow"
      style={{ margin: "0 auto", width: "100%" }}
      onSubmit={submit}
    >
      <label htmlFor="course-name" className="label">
        Course name
      </label>
      <div className="row">
        <input
          id="course-name"
          className="text-input"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. Cloud Computing"
          maxLength={200}
          autoFocus
          required
        />
        <button
          type="submit"
          className="button button-primary"
          disabled={!name.trim() || create.isPending}
        >
          Create course
        </button>
        <button type="button" className="link-button" onClick={onCancel}>
          Cancel
        </button>
      </div>
      <ErrorNote error={create.error} />
    </form>
  );
}
