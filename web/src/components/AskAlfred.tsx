// "Ask Alfred": the student's own question about a practice question, answered from the
// document the question was written from. Each one is a model call, so nothing is asked
// until the student opens the box and sends something.
import { type FormEvent, useState } from "react";

import type { AskOut } from "../api/client";
import { useAskAlfred, useAsks } from "../api/hooks";
import { AlfredSays } from "./Alfred";
import { SpinnerIcon } from "./icons";
import { ErrorNote } from "./Status";

export const ASK_COST = "under 1¢";
const MAX_LENGTH = 1000;

export function AskAlfred({ questionId }: { questionId: string }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const asks = useAsks(questionId, open);
  const ask = useAskAlfred(questionId);
  const waiting = asks.data?.some((a) => a.status === "queued" || a.status === "working") ?? false;

  if (!open) {
    return (
      <button type="button" className="link-button" onClick={() => setOpen(true)}>
        Ask Alfred about this
      </button>
    );
  }

  function send(event: FormEvent) {
    event.preventDefault();
    const question = text.trim();
    if (!question || ask.isPending || waiting) return;
    ask.mutate(question, { onSuccess: () => setText("") });
  }

  return (
    <section className="ask stack-tight" aria-label="Ask Alfred">
      {asks.data?.map((asked) => (
        <Asked key={asked.id} asked={asked} />
      ))}
      <ErrorNote error={asks.error} />
      <form className="ask-form" onSubmit={send}>
        <label htmlFor={`ask-${questionId}`} className="eyebrow">
          Ask Alfred about this question
        </label>
        <div className="ask-row">
          <input
            id={`ask-${questionId}`}
            className="text-input"
            value={text}
            maxLength={MAX_LENGTH}
            autoFocus
            placeholder="Why is that the answer? What if…?"
            onChange={(event) => setText(event.target.value)}
          />
          <button
            type="submit"
            className="button button-small"
            disabled={!text.trim() || ask.isPending || waiting}
          >
            Ask
          </button>
        </div>
        <span className="small muted">
          Answered from your material · API credit: {ASK_COST} a question
        </span>
      </form>
      <ErrorNote error={ask.error} />
    </section>
  );
}

function Asked({ asked }: { asked: AskOut }) {
  return (
    <div className="stack-tight">
      <div>
        <span className="eyebrow">You asked</span>
        <blockquote className="your-answer">{asked.text}</blockquote>
      </div>
      {asked.status === "failed" ? (
        <p className="error" role="alert">
          {asked.error ?? "Alfred couldn't answer."}
        </p>
      ) : asked.answer === null ? (
        <p className="small muted thinking" role="status">
          <SpinnerIcon /> Looking it up in your material…
        </p>
      ) : (
        <AlfredSays>
          <p className="alfred-line" role="status">
            {asked.answer}
          </p>
          {asked.source && (
            <div className="source">
              <span className="eyebrow">
                Where I found it · {asked.source.document_name}, {asked.source.unit}{" "}
                {asked.source.page}
              </span>
              <blockquote>“{asked.source.quote}”</blockquote>
            </div>
          )}
          {asked.notes.map((note) => (
            <p key={note} className="small muted">
              {note}
            </p>
          ))}
        </AlfredSays>
      )}
    </div>
  );
}
