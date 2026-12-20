import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import type { CodingSummary, MockSummary, ProblemOut, TopicStrength } from "../api/client";
import { useCreateMix, useCreateSet, useSpace, useStartMock } from "../api/hooks";
import { byPattern, describeProblem, solvedLine } from "../coding";
import { AlfredSays } from "../components/Alfred";
import { Preview } from "../components/Documents";
import { Meter } from "../components/Meter";
import { SetList } from "../components/Sets";
import { ErrorNote, Loading } from "../components/Status";
import {
  MIX_QUESTIONS,
  NEW_QUESTIONS,
  NEW_SET_COST,
  type QuestionSource,
  type TopicRow,
  describeTopic,
  mixedSets,
  topicRows,
  trackLine,
} from "../drills";
import { MOCK_COST, STAGES, describeMock } from "../mock";
import { plural } from "../quiz";
import { useTitle } from "../title";
import { describeStrength, dueNote } from "../today";

const SOURCE_KEY = "alfred.questionSource";

/** The bank by default, so nothing spends credit unless asked; the choice is remembered. */
function useQuestionSource(): [QuestionSource, (source: QuestionSource) => void] {
  const [source, setSource] = useState<QuestionSource>(() =>
    localStorage.getItem(SOURCE_KEY) === "claude" ? "claude" : "bank",
  );
  return [
    source,
    (next) => {
      localStorage.setItem(SOURCE_KEY, next);
      setSource(next);
    },
  ];
}

/** A drill track: its topics, each practiced from the bank or with new questions from Claude. */
export function TrackPage() {
  const { trackId = "" } = useParams();
  const track = useSpace(trackId);
  const [source, setSource] = useQuestionSource();
  const [reading, setReading] = useState<string | null>(null);
  useTitle(track.data?.name);

  if (!track.data) return <Loading error={track.error} />;
  const rows = topicRows(track.data);
  const banked = rows.reduce((sum, row) => sum + (row.bank?.questions ?? 0), 0);
  const written = track.data.sets.filter((s) => s.origin === "generated");
  const mixes = mixedSets(track.data);
  const notes = rows.find((row) => row.notes.id === reading)?.notes;

  return (
    <div className="stack">
      <div>
        <nav aria-label="Breadcrumb" className="breadcrumb">
          <Link to="/drills">Interview prep</Link> / {track.data.name}
        </nav>
        <h1>{track.data.name}</h1>
        <p className="subtitle">
          {plural(rows.length, "topic")} · {plural(banked, "question")} in the bank
        </p>
      </div>

      <AlfredSays tone="lit">
        <p className="alfred-line">{trackLine(track.data, source)}</p>
      </AlfredSays>

      <MixLine trackId={trackId} due={track.data.review.due} />

      <fieldset className="field">
        <legend>Questions from</legend>
        <div className="choices">
          <button
            type="button"
            className="choice"
            aria-pressed={source === "bank"}
            onClick={() => setSource("bank")}
          >
            <span className="choice-label">The question bank</span>
            <span className="choice-sub">Free · checked ahead of time</span>
          </button>
          <button
            type="button"
            className="choice"
            aria-pressed={source === "claude"}
            onClick={() => setSource("claude")}
          >
            <span className="choice-label">New from Claude</span>
            <span className="choice-sub">API credit · {NEW_SET_COST} per set</span>
          </button>
        </div>
      </fieldset>

      <section className="stack-tight">
        <h2>Topics</h2>
        <div className="card list">
          {rows.map((row) => (
            <TopicLine
              key={row.notes.id}
              trackId={trackId}
              row={row}
              strength={track.data.strengths.find((s) => s.document_id === row.notes.id)}
              source={source}
              reading={row.notes.id === reading}
              onToggleNotes={() => setReading(row.notes.id === reading ? null : row.notes.id)}
            />
          ))}
        </div>
        {notes && <Preview document={notes} label="Notes" />}
      </section>

      {track.data.coding.length > 0 && <CodingSection problems={track.data.coding} />}

      {track.data.problems.length > 0 && (
        <MockSection
          trackId={trackId}
          problems={track.data.problems}
          interviews={track.data.mock_interviews}
        />
      )}

      {mixes.length > 0 && (
        <section className="stack-tight">
          <h2>Mixed sets</h2>
          <SetList sets={mixes} empty="" />
        </section>
      )}

      <section className="stack-tight">
        <h2>Written by Claude</h2>
        <SetList
          sets={written}
          empty="None yet. Choose New from Claude above to have fresh questions written."
        />
      </section>
    </div>
  );
}

/** Coding problems, grouped by the pattern each one practises. */
function CodingSection({ problems }: { problems: CodingSummary[] }) {
  return (
    <section className="stack-tight">
      <div className="row">
        <h2>Coding problems</h2>
        <span className="small muted mono">{solvedLine(problems)}</span>
      </div>
      <p className="small muted">
        Write Python in the browser and run it against hidden tests. It runs on your machine, so
        it's free.
      </p>
      <div className="card list">
        {byPattern(problems).map((group) =>
          group.problems.map((problem) => (
            <div key={problem.id} className="list-row">
              <div className="list-main">
                <span className="list-title">{problem.title}</span>
                <span className="small muted mono">
                  {group.label} · {describeProblem(problem)}
                </span>
              </div>
              <div className="list-side">
                <Link
                  to={`/coding/${problem.id}`}
                  className={`button button-small${problem.solved ? "" : " button-primary"}`}
                >
                  {problem.solved ? "Open" : problem.submissions > 0 ? "Continue" : "Solve"}
                  <span className="visually-hidden">: {problem.title}</span>
                </Link>
              </div>
            </div>
          )),
        )}
      </div>
    </section>
  );
}

/** Mock design interviews: the track's problems, and the interviews taken so far. */
function MockSection({
  trackId,
  problems,
  interviews,
}: {
  trackId: string;
  problems: ProblemOut[];
  interviews: MockSummary[];
}) {
  const start = useStartMock(trackId);
  const navigate = useNavigate();
  const begin = (problemId: string) =>
    start.mutate(problemId, { onSuccess: (interview) => navigate(`/mock/${interview.id}`) });

  return (
    <section className="stack-tight">
      <h2>Mock interview</h2>
      <p className="small muted">
        I'll interview you through {STAGES.length} stages, from requirements to trade-offs, then
        score each one. That uses your API credit: {MOCK_COST} an interview.
      </p>
      <ErrorNote error={start.error} />
      <div className="card list">
        {problems.map((problem) => (
          <div key={problem.id} className="list-row">
            <div className="list-main">
              <span className="list-title">{problem.title}</span>
              <span className="small muted">{problem.prompt}</span>
            </div>
            <div className="list-side">
              <button
                type="button"
                className="button button-primary button-small"
                disabled={start.isPending}
                onClick={() => begin(problem.id)}
              >
                Start
              </button>
            </div>
          </div>
        ))}
      </div>
      {interviews.length > 0 && (
        <div className="card list">
          {[...interviews].reverse().map((interview) => (
            <div key={interview.id} className="list-row">
              <div className="list-main">
                <span className="list-title">{interview.title}</span>
                <span className="small muted mono">{describeMock(interview)}</span>
              </div>
              <div className="list-side">
                <Link to={`/mock/${interview.id}`} className="button button-small">
                  {interview.status === "done" ? "Scorecard" : "Continue"}
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/** One set from every topic: what was missed comes back first. Free, whichever source is on. */
function MixLine({ trackId, due }: { trackId: string; due: number }) {
  const create = useCreateMix(trackId);
  const navigate = useNavigate();

  return (
    <div className="card list">
      <div className="list-row">
        <div className="list-main">
          <span className="list-title">All topics, mixed</span>
          <span className="small muted mono">
            {dueNote(due)}
            {MIX_QUESTIONS} questions · due ones come back first · free
          </span>
          <ErrorNote error={create.error} />
        </div>
        <div className="list-side">
          <button
            type="button"
            className="button button-primary button-small"
            disabled={create.isPending}
            onClick={() =>
              create.mutate(MIX_QUESTIONS, { onSuccess: (set) => navigate(`/sets/${set.id}`) })
            }
          >
            Start a mixed set
          </button>
        </div>
      </div>
    </div>
  );
}

function TopicLine({
  trackId,
  row,
  strength,
  source,
  reading,
  onToggleNotes,
}: {
  trackId: string;
  row: TopicRow;
  strength: TopicStrength | undefined;
  source: QuestionSource;
  reading: boolean;
  onToggleNotes: () => void;
}) {
  const create = useCreateSet(trackId);
  const navigate = useNavigate();
  const known = describeStrength(strength);

  function writeNew() {
    create.mutate(
      { document_ids: [row.notes.id], count: NEW_QUESTIONS, format: "mixed" },
      { onSuccess: (set) => navigate(`/sets/${set.id}`) },
    );
  }

  return (
    <div className="list-row">
      <div className="list-main">
        <span className="list-title">{row.notes.name}</span>
        <span className="small muted mono">{describeTopic(row)}</span>
        {strength && known && (
          <span className="topic-strength small muted mono">
            <Meter right={strength.right} answered={strength.answered} total={strength.questions} />
            {known}
          </span>
        )}
        <ErrorNote error={create.error} />
      </div>
      <div className="list-side">
        <button
          type="button"
          className="button button-small"
          aria-expanded={reading}
          onClick={onToggleNotes}
        >
          {reading ? "Hide notes" : "Notes"}
        </button>
        {source === "claude" ? (
          <button
            type="button"
            className="button button-primary button-small"
            disabled={create.isPending}
            onClick={writeNew}
          >
            {create.isPending ? "Asking Claude…" : `Write ${NEW_QUESTIONS} new`}
          </button>
        ) : (
          row.bank && (
            <Link to={`/sets/${row.bank.id}`} className="button button-primary button-small">
              Practice
            </Link>
          )
        )}
      </div>
    </div>
  );
}
