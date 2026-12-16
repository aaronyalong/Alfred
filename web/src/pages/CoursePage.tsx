import { Link, useNavigate, useParams } from "react-router-dom";

import type { SetSummary } from "../api/client";
import { useDeleteSpace, useSpace } from "../api/hooks";
import { courseSuggestion } from "../alfred";
import { AlfredSays } from "../components/Alfred";
import { DocumentList, UploadZone } from "../components/Documents";
import { ErrorNote, Loading, Pill } from "../components/Status";
import { FORMAT_LABELS, percent, plural } from "../quiz";

export function CoursePage() {
  const { courseId = "" } = useParams();
  const course = useSpace(courseId);

  if (!course.data) return <Loading error={course.error} />;
  const { name, documents, sets } = course.data;
  const anyReady = documents.some((d) => d.status === "ready");
  const suggestion = courseSuggestion(course.data);

  return (
    <div className="stack">
      <div>
        <nav aria-label="Breadcrumb" className="breadcrumb">
          <Link to="/">Courses</Link> / {name}
        </nav>
        <h1>{name}</h1>
        <p className="subtitle">
          {plural(documents.length, "document")} · {plural(sets.length, "practice set")}
        </p>
      </div>

      <AlfredSays tone="lit">
        <div className="row">
          <p className="alfred-line">{suggestion.line}</p>
          {suggestion.action && (
            <Link to={suggestion.action.to} className="button button-primary">
              {suggestion.action.label}
            </Link>
          )}
        </div>
      </AlfredSays>

      <UploadZone
        spaceId={courseId}
        title="Drop course files here"
        hint="Slides, PDFs or Word files · up to 50 MB each · originals are deleted after reading"
      />

      <section className="stack-tight">
        <h2>Documents</h2>
        <DocumentList documents={documents} />
      </section>

      <section className="stack-tight">
        <div className="row">
          <h2>Practice sets</h2>
          {anyReady ? (
            <Link to={`/courses/${courseId}/new`} className="button button-primary">
              New practice set
            </Link>
          ) : (
            <span className="muted small">Needs a document that is ready.</span>
          )}
        </div>
        <div className="card list">
          {sets.length === 0 && <div className="empty">No practice sets yet.</div>}
          {sets.map((set) => (
            <SetRow key={set.id} set={set} />
          ))}
        </div>
      </section>

      <DeleteCourse courseId={courseId} name={name} />
    </div>
  );
}

function SetRow({ set }: { set: SetSummary }) {
  const date = new Date(set.created_at).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
  });
  const size = set.status === "ready" ? set.questions : set.count;
  return (
    <Link to={`/sets/${set.id}`} className="list-row">
      <div className="list-main">
        <span className="list-title">{set.name}</span>
        <span className="small muted mono">
          {plural(size, "question")} · {FORMAT_LABELS[set.format]} · {date}
        </span>
        {set.error && <span className="small error">{set.error}</span>}
      </div>
      <div className="list-side">
        <SetStatus set={set} />
      </div>
    </Link>
  );
}

function SetStatus({ set }: { set: SetSummary }) {
  switch (set.status) {
    case "failed":
      return <Pill tone="bad">Failed</Pill>;
    case "queued":
      return <Pill tone="wait">Queued</Pill>;
    case "generating":
      return <Pill tone="wait">Writing questions…</Pill>;
    case "ready":
      return set.last_score ? (
        <strong>{percent(set.last_score.correct, set.last_score.total)}</strong>
      ) : (
        <span className="muted small">Not taken yet</span>
      );
  }
}

function DeleteCourse({ courseId, name }: { courseId: string; name: string }) {
  const remove = useDeleteSpace();
  const navigate = useNavigate();

  function confirmAndDelete() {
    const question = `Delete "${name}" with all its documents, practice sets and results?`;
    if (window.confirm(question)) remove.mutate(courseId, { onSuccess: () => navigate("/") });
  }

  return (
    <div>
      <button
        type="button"
        className="link-button quiet"
        disabled={remove.isPending}
        onClick={confirmAndDelete}
      >
        Delete this course
      </button>
      <ErrorNote error={remove.error} />
    </div>
  );
}
