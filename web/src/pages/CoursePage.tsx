import { Link, useNavigate, useParams } from "react-router-dom";

import { useDeleteSpace, useSpace } from "../api/hooks";
import { courseSuggestion } from "../alfred";
import { AlfredSays } from "../components/Alfred";
import { DocumentList, UploadZone } from "../components/Documents";
import { SetList } from "../components/Sets";
import { ErrorNote, Loading } from "../components/Status";
import { plural } from "../quiz";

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
          <Link to="/courses">Courses</Link> / {name}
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
        <SetList sets={sets} empty="No practice sets yet." />
      </section>

      <DeleteCourse courseId={courseId} name={name} />
    </div>
  );
}

function DeleteCourse({ courseId, name }: { courseId: string; name: string }) {
  const remove = useDeleteSpace();
  const navigate = useNavigate();

  function confirmAndDelete() {
    const question = `Delete "${name}" with all its documents, practice sets and results?`;
    if (window.confirm(question))
      remove.mutate(courseId, { onSuccess: () => navigate("/courses") });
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
