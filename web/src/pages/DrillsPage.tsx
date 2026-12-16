import { Link } from "react-router-dom";

import { useSpaces } from "../api/hooks";
import { AlfredSays } from "../components/Alfred";
import { Loading } from "../components/Status";
import { plural } from "../quiz";

/** Interview prep drills: the built-in tracks. */
export function DrillsPage() {
  const tracks = useSpaces("drills");

  return (
    <div className="stack">
      <div>
        <h1>Drills</h1>
        <p className="subtitle">Concepts interviewers ask about, topic by topic</p>
      </div>
      <AlfredSays tone="lit">
        <p className="alfred-line">
          Each topic has notes to read and a question bank to practice, free. When you've learned
          the bank, I can write new questions from the same notes.
        </p>
      </AlfredSays>

      {!tracks.data ? (
        <Loading error={tracks.error} />
      ) : tracks.data.length === 0 ? (
        <p className="muted">
          No drills are loaded. Run <code>alfred drills</code> to load them.
        </p>
      ) : (
        <div className="course-grid">
          {tracks.data.map((track) => (
            <Link key={track.id} to={`/drills/${track.id}`} className="card course-card">
              <span className="course-name">{track.name}</span>
              <span className="course-meta">{plural(track.documents, "topic")}</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
