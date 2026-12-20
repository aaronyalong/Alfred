// A space's documents: uploading them, the list of what was read, and a preview of the
// text read from each. Shared by every kind of space.
import { type DragEvent, useRef, useState } from "react";

import type { DocumentOut } from "../api/client";
import { useDocumentPages, useUploadDocument } from "../api/hooks";
import { plural } from "../quiz";
import { UploadIcon } from "./icons";
import { Loading, Pill } from "./Status";

const ACCEPTED = ".pdf,.pptx,.docx,.html,.htm";
const BADGES: Record<string, string> = {
  pdf: "PDF",
  pptx: "PPTX",
  docx: "DOCX",
  html: "WEB",
  markdown: "NOTES",
};

export function UploadZone({
  spaceId,
  title,
  hint,
}: {
  spaceId: string;
  title: string;
  hint: string;
}) {
  const upload = useUploadDocument(spaceId);
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  // Uploads run one after another, so a failure can name its file.
  const [failures, setFailures] = useState<string[]>([]);
  const [sending, setSending] = useState(0);

  async function send(files: FileList | null) {
    if (!files?.length) return;
    setFailures([]);
    setSending(files.length);
    for (const file of Array.from(files)) {
      try {
        await upload.mutateAsync(file);
      } catch (error) {
        const reason = error instanceof Error ? error.message : "upload failed";
        setFailures((earlier) => [...earlier, `${file.name}: ${reason}`]);
      }
      setSending((left) => left - 1);
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    void send(event.dataTransfer.files);
  }

  return (
    <div
      className={over ? "dropzone over" : "dropzone"}
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <span className="dropzone-icon">
        <UploadIcon />
      </span>
      <div className="dropzone-title">{title}</div>
      <div className="muted small">{hint}</div>
      <input
        ref={input}
        id="file-input"
        type="file"
        aria-label="Files to add"
        className="visually-hidden"
        accept={ACCEPTED}
        multiple
        tabIndex={-1}
        onChange={(event) => {
          void send(event.target.files);
          event.target.value = ""; // so the same file can be chosen again
        }}
      />
      <button
        type="button"
        className="button button-primary"
        disabled={sending > 0}
        onClick={() => input.current?.click()}
      >
        {sending > 0 ? `Uploading ${plural(sending, "file")}…` : "Choose files"}
      </button>
      {failures.map((failure) => (
        <p key={failure} className="error" role="alert">
          {failure}
        </p>
      ))}
    </div>
  );
}

/** The documents of a space, each with a preview of the text read from it. */
export function DocumentList({ documents }: { documents: DocumentOut[] }) {
  const [previewId, setPreviewId] = useState<string | null>(null);
  const preview = documents.find((d) => d.id === previewId && d.status === "ready");
  return (
    <>
      <div className="card list">
        {documents.length === 0 && <div className="empty">No documents yet.</div>}
        {documents.map((document) => (
          <DocumentRow
            key={document.id}
            document={document}
            previewing={document.id === previewId}
            onTogglePreview={() => setPreviewId(document.id === previewId ? null : document.id)}
          />
        ))}
      </div>
      {preview && <Preview document={preview} />}
    </>
  );
}

function DocumentRow({
  document,
  previewing,
  onTogglePreview,
}: {
  document: DocumentOut;
  previewing: boolean;
  onTogglePreview: () => void;
}) {
  return (
    <div className="list-row">
      <DocumentBadge document={document} />
      <div className="list-main">
        <span className="list-title">{document.name}</span>
        {document.url && (
          <a href={document.url} target="_blank" rel="noreferrer" className="small mono">
            {shortUrl(document.url)}
          </a>
        )}
        <span className="small muted mono">{describeDocument(document)}</span>
        {document.error && <span className="small error">{document.error}</span>}
      </div>
      <div className="list-side">
        <DocumentPill document={document} />
        {document.status === "ready" && (
          <button
            type="button"
            className="button button-small"
            aria-expanded={previewing}
            onClick={onTogglePreview}
          >
            {previewing ? "Hide preview" : "Preview"}
          </button>
        )}
      </div>
    </div>
  );
}

function describeDocument(document: DocumentOut): string {
  if (document.status !== "ready") return "";
  const parts = [
    plural(document.pages ?? 0, document.unit ?? "page"),
    plural(document.topics ?? 0, "topic"),
  ];
  if (document.flagged_pages) {
    parts.push(`${plural(document.flagged_pages, document.unit ?? "page")} with notes`);
  }
  return parts.join(" · ");
}

/** The file type: the parsed format, or until it is read, a guess from the name or address. */
function DocumentBadge({ document }: { document: DocumentOut }) {
  const kind = document.format ?? guessFormat(document);
  return (
    <span className={`doc-badge ${kind}`} aria-hidden="true">
      {BADGES[kind] ?? "FILE"}
    </span>
  );
}

function guessFormat({ name, url }: DocumentOut): string {
  const extension = (url ?? name).toLowerCase().split(/[?#]/)[0]!.split(".").pop() ?? "";
  if (extension in BADGES) return extension;
  return url ? "html" : "";
}

function shortUrl(url: string): string {
  return url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");
}

function DocumentPill({ document }: { document: DocumentOut }) {
  switch (document.status) {
    case "ready":
      return <Pill tone="good">Ready</Pill>;
    case "failed":
      return <Pill tone="bad">Failed</Pill>;
    case "parsing":
      return <Pill tone="wait">Reading…</Pill>;
    case "queued":
      return <Pill tone="wait">Queued</Pill>;
  }
}

/** A document's text, one page, slide or section at a time. */
export function Preview({
  document,
  label = "Extracted text",
}: {
  document: DocumentOut;
  label?: string;
}) {
  const pages = useDocumentPages(document.id);
  const [index, setIndex] = useState(0);

  if (!pages.data) {
    return (
      <div className="card preview">
        <Loading error={pages.error} />
      </div>
    );
  }
  const { unit } = pages.data;
  const total = pages.data.pages.length;
  const page = pages.data.pages[Math.min(index, total - 1)];
  if (!page) return null;

  return (
    <div className="card preview">
      <div className="row">
        <span className="list-title">
          {label} · {document.name}
        </span>
        <span className="list-side">
          <button
            type="button"
            className="button button-small"
            disabled={index === 0}
            onClick={() => setIndex(index - 1)}
          >
            Previous
          </button>
          <span className="small muted">
            {capitalize(unit)} {page.number} of {total}
          </span>
          <button
            type="button"
            className="button button-small"
            disabled={index >= total - 1}
            onClick={() => setIndex(index + 1)}
          >
            Next
          </button>
        </span>
      </div>
      {page.issues.map((issue) => (
        <span key={issue} className="small caution">
          Note: {issue}
        </span>
      ))}
      <div className="preview-text">{page.text || "(no text on this " + unit + ")"}</div>
      <span className="small muted">
        Check this before generating: questions are only as good as the extracted text.
      </span>
    </div>
  );
}

function capitalize(word: string): string {
  return word.charAt(0).toUpperCase() + word.slice(1);
}
