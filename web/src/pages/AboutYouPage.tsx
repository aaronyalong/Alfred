import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";

import type { DocumentOut, ImportIn, ImportOut } from "../api/client";
import { useCreateImport, useCreateSet, useCreateSpace, useSpace, useSpaces } from "../api/hooks";
import { aboutYouSuggestion } from "../alfred";
import { AlfredSays } from "../components/Alfred";
import { DocumentList, UploadZone } from "../components/Documents";
import { SetList } from "../components/Sets";
import { ROUND_QUESTIONS } from "../interview";
import { ErrorNote, Loading, Pill } from "../components/Status";
import { plural } from "../quiz";
import { useTitle } from "../title";

/** "About you": what Alfred knows about the user, read from their own site, code and resume.
 * There is one such space; it is created with the first import. */
export function AboutYouPage() {
  const spaces = useSpaces("personal");
  useTitle("About you");
  if (!spaces.data) return <Loading error={spaces.error} />;
  const space = spaces.data[0];
  return space ? <AboutYou spaceId={space.id} /> : <Intro />;
}

function Intro() {
  return (
    <div className="stack">
      <Heading />
      <AlfredSays tone="lit">
        <p className="alfred-line">{aboutYouSuggestion(undefined).line}</p>
      </AlfredSays>
      <ImportForm spaceId={null} />
    </div>
  );
}

function AboutYou({ spaceId }: { spaceId: string }) {
  const space = useSpace(spaceId);
  if (!space.data) return <Loading error={space.error} />;
  const { documents, imports, sets } = space.data;
  const ready = documents.filter((d) => d.status === "ready");

  return (
    <div className="stack">
      <Heading />
      <AlfredSays tone="lit">
        <div className="row">
          <p className="alfred-line">{aboutYouSuggestion(space.data).line}</p>
          {ready.length > 0 && <StartRound spaceId={spaceId} documents={ready} />}
        </div>
      </AlfredSays>
      {sets.length > 0 && (
        <section className="stack-tight">
          <h2>Interview rounds</h2>
          <SetList sets={sets} empty="No rounds yet." />
        </section>
      )}
      <ImportForm spaceId={spaceId} />
      {imports.length > 0 && (
        <section className="stack-tight">
          <h2>Imports</h2>
          <div className="card list">
            {imports.map((item) => (
              <ImportRow key={item.id} item={item} />
            ))}
          </div>
        </section>
      )}
      <section className="stack-tight">
        <h2>What I've read</h2>
        <DocumentList documents={documents} />
      </section>
      <UploadZone
        spaceId={spaceId}
        title="Add your resume"
        hint="Or anything your site leaves out · PDF or Word · originals are deleted after reading"
      />
    </div>
  );
}

/** Starts a round over everything read so far, and opens it. */
function StartRound({ spaceId, documents }: { spaceId: string; documents: DocumentOut[] }) {
  const create = useCreateSet(spaceId);
  const navigate = useNavigate();

  function start() {
    create.mutate(
      { document_ids: documents.map((d) => d.id), count: ROUND_QUESTIONS, format: "interview" },
      { onSuccess: (round) => navigate(`/sets/${round.id}`) },
    );
  }

  return (
    <div className="stack-tight">
      <button
        type="button"
        className="button button-primary"
        disabled={create.isPending}
        onClick={start}
      >
        {create.isPending ? "Starting…" : "Start an interview round"}
      </button>
      <ErrorNote error={create.error} />
    </div>
  );
}

function Heading() {
  return (
    <div>
      <h1>About you</h1>
      <p className="subtitle">
        What an interviewer reads before meeting you: your site, your code, your resume.
      </p>
    </div>
  );
}

function ImportForm({ spaceId }: { spaceId: string | null }) {
  const createSpace = useCreateSpace("personal");
  const createImport = useCreateImport();
  const [website, setWebsite] = useState("");
  const [github, setGithub] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const wanted: ImportIn[] = [];
    if (website.trim()) wanted.push({ kind: "website", source: website });
    if (github.trim()) wanted.push({ kind: "github", source: github });
    if (wanted.length === 0) return;

    setSending(true);
    setError(null);
    try {
      const id = spaceId ?? (await createSpace.mutateAsync("About you")).id;
      // One after another, so the first bad address stops the rest and is the one shown.
      for (const body of wanted) await createImport.mutateAsync({ spaceId: id, ...body });
      setWebsite("");
      setGithub("");
    } catch (failure) {
      setError(failure instanceof Error ? failure : new Error("Something went wrong."));
    } finally {
      setSending(false);
    }
  }

  return (
    <form className="card card-pad stack-tight" onSubmit={(event) => void submit(event)}>
      <div className="import-fields">
        <div className="field">
          <label htmlFor="website" className="label">
            Your website
          </label>
          <input
            id="website"
            className="text-input"
            placeholder="yourname.com"
            value={website}
            onChange={(event) => setWebsite(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="github" className="label">
            GitHub username
          </label>
          <input
            id="github"
            className="text-input"
            placeholder="octocat"
            value={github}
            onChange={(event) => setGithub(event.target.value)}
          />
        </div>
      </div>
      <div className="row">
        <span className="small muted">
          Public pages only: what I read is sent to Claude to write questions. Up to 20 pages from
          your site and 15 repositories.
        </span>
        <button
          type="submit"
          className="button button-primary"
          disabled={sending || !(website.trim() || github.trim())}
        >
          {sending ? "Starting…" : "Read them"}
        </button>
      </div>
      <ErrorNote error={error} />
    </form>
  );
}

function ImportRow({ item }: { item: ImportOut }) {
  return (
    <div className="list-row">
      <div className="list-main">
        <span className="list-title">
          {item.kind === "github" ? `GitHub · ${item.source}` : item.source}
        </span>
        {item.status === "done" && <ImportResult item={item} />}
        {item.error && <span className="small error">{item.error}</span>}
      </div>
      <div className="list-side">
        <ImportPill item={item} />
      </div>
    </div>
  );
}

function ImportResult({ item }: { item: ImportOut }) {
  const found = `found ${plural(item.documents ?? 0, "document")}`;
  if (item.skipped.length === 0) return <span className="small muted mono">{found}</span>;
  return (
    <details className="small muted">
      <summary className="mono">
        {found} · {plural(item.skipped.length, "note")}
      </summary>
      <ul>
        {item.skipped.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
    </details>
  );
}

function ImportPill({ item }: { item: ImportOut }) {
  switch (item.status) {
    case "queued":
      return <Pill tone="wait">Queued</Pill>;
    case "fetching":
      return <Pill tone="wait">Fetching…</Pill>;
    case "done":
      return <Pill tone="good">Done</Pill>;
    case "failed":
      return <Pill tone="bad">Failed</Pill>;
  }
}
