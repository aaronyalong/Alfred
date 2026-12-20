import { Link } from "react-router-dom";

import { useToday } from "../api/hooks";
import { AlfredSays } from "../components/Alfred";
import { Meter } from "../components/Meter";
import { Loading } from "../components/Status";
import { useTitle } from "../title";
import { describeTrack, progressLines } from "../today";

/** Interview prep: the built-in tracks with what each holds and how far along it is, and the
 * way to "About you". */
export function DrillsPage() {
  const today = useToday();
  useTitle("Interview prep");

  return (
    <div className="stack">
      <div>
        <h1>Interview prep</h1>
        <p className="subtitle">Concepts, coding problems and mock interviews, track by track</p>
      </div>
      <AlfredSays tone="lit">
        <p className="alfred-line">
          Each topic has notes to read and a question bank to practice, free. Some tracks also have
          coding problems and mock interviews. Not sure where to start? <Link to="/">Home</Link> has
          today's plan.
        </p>
      </AlfredSays>

      {!today.data ? (
        <Loading error={today.error} />
      ) : today.data.tracks.length === 0 ? (
        <p className="muted">
          No interview prep is loaded. Run <code>alfred drills</code> to load it.
        </p>
      ) : (
        <div className="course-grid">
          {today.data.tracks.map((track) => (
            <Link key={track.id} to={`/drills/${track.id}`} className="card course-card">
              <span className="stack-tight">
                <span className="course-name">{track.name}</span>
                <span className="course-meta">{describeTrack(track)}</span>
              </span>
              <span className="stack-tight">
                <Meter right={track.right} answered={track.answered} total={track.questions} />
                <span className="course-meta progress-lines">
                  {progressLines(track).map((line) => (
                    <span key={line}>{line}</span>
                  ))}
                </span>
              </span>
            </Link>
          ))}
          <Link to="/interview" className="card course-card">
            <span className="stack-tight">
              <span className="course-name">Full interview</span>
              <span className="course-meta">Coding, system design and About you, on a clock</span>
            </span>
            <span className="course-meta">About an hour, with one report at the end</span>
          </Link>
          <Link to="/about-you" className="card course-card">
            <span className="stack-tight">
              <span className="course-name">About you</span>
              <span className="course-meta">Questions about your own work</span>
            </span>
            <span className="course-meta">Interview rounds built from your own material</span>
          </Link>
        </div>
      )}
    </div>
  );
}
