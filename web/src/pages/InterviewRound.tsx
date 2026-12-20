import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import type { FeedbackOut, InterviewQuestion, Rating, ResponseOut, SetDetail } from "../api/client";
import { useAnswerQuestion, useContinueResponse, useRefreshSet, useResponse } from "../api/hooks";
import { AlfredSays } from "../components/Alfred";
import { CheckIcon, CrossIcon, SpinnerIcon } from "../components/icons";
import { ErrorNote, Pill } from "../components/Status";
import {
  FOLLOW_UPS,
  KIND_LABELS,
  LAST_TIME,
  RATING_LABELS,
  followUpsOn,
  lengthNote,
  rememberFollowUps,
  replyNote,
  roundRemark,
  segmentClass,
} from "../interview";
import { spacePath } from "../paths";
import { describeSource } from "../quiz";

type Outcome = Rating | "skipped";

/** An interview round: one open question at a time. Alfred reads each answer, may ask a
 * follow-up or two that dig deeper, then gives feedback on the whole exchange. */
export function InterviewRound({ set }: { set: SetDetail }) {
  const questions = set.items.filter(
    (item): item is InterviewQuestion => item.type === "interview",
  );
  const [index, setIndex] = useState(0);
  const [outcomes, setOutcomes] = useState<Record<string, Outcome>>({});
  const question = questions[index];

  if (!question) {
    const retake = () => {
      setOutcomes({});
      setIndex(0);
    };
    return <Summary set={set} questions={questions} outcomes={outcomes} onRetake={retake} />;
  }
  const outcome = outcomes[question.id];
  const record = (result: Outcome) => setOutcomes({ ...outcomes, [question.id]: result });

  return (
    <div className="reading stack-tight">
      <h1 className="visually-hidden">{set.name}</h1>
      <div className="quiz-top">
        <div className="row small muted mono">
          <span>
            Question {index + 1} of {questions.length}
          </span>
          <span>
            {set.space_name} / {set.name}
          </span>
        </div>
        <div className="segments" aria-hidden="true">
          {questions.map((item, i) => (
            <span key={item.id} className={segmentClass(outcomes[item.id], i === index)} />
          ))}
        </div>
      </div>

      {/* Keyed, so each question starts with an empty answer. */}
      <QuestionCard key={question.id} question={question} onRated={record} />

      <div className="row">
        {outcome === undefined ? (
          <button type="button" className="link-button quiet" onClick={() => record("skipped")}>
            Skip this question
          </button>
        ) : (
          <span />
        )}
        {outcome !== undefined && (
          <button
            type="button"
            className="button button-primary"
            onClick={() => setIndex(index + 1)}
          >
            {index + 1 < questions.length ? "Next question" : "Finish round"}
          </button>
        )}
      </div>
    </div>
  );
}

function QuestionCard({
  question,
  onRated,
}: {
  question: InterviewQuestion;
  onRated: (rating: Rating) => void;
}) {
  const [text, setText] = useState("");
  const [followUps, setFollowUps] = useState(followUpsOn);
  const [responseId, setResponseId] = useState<string | null>(null);
  const answer = useAnswerQuestion();
  const response = useResponse(responseId);
  const rating = response.data?.feedback?.rating;

  // Tells the round once the feedback arrives, so its progress shows the rating.
  useEffect(() => {
    if (rating) onRated(rating);
  }, [rating]); // not onRated: it is a new function on every render of the round

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    answer.mutate(
      { questionId: question.id, text, followUps: followUps ? FOLLOW_UPS : 0 },
      { onSuccess: (created) => setResponseId(created.id) },
    );
  }

  function toggleFollowUps(on: boolean) {
    setFollowUps(on);
    rememberFollowUps(on);
  }

  return (
    <div className="card question-card">
      <div className="row">
        <span className="eyebrow">{KIND_LABELS[question.kind]}</span>
        {responseId === null && question.last_rating && (
          <span className={`small mono last-time rating-${question.last_rating}`}>
            {LAST_TIME[question.last_rating]}
          </span>
        )}
      </div>
      <h2 className="stem">{question.question}</h2>

      {responseId === null ? (
        <form className="stack-tight" onSubmit={submit}>
          <label htmlFor="answer" className="visually-hidden">
            Your answer
          </label>
          <textarea
            id="answer"
            className="text-input answer-input"
            placeholder="Answer as you would out loud, in the first person."
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <div className="row">
            <span className="small muted mono">{lengthNote(text)}</span>
            <button
              type="submit"
              className="button button-primary"
              disabled={!text.trim() || answer.isPending}
            >
              {answer.isPending ? "Sending…" : followUps ? "Answer" : "Get feedback"}
            </button>
          </div>
          <label className="check small muted">
            <input
              type="checkbox"
              checked={followUps}
              onChange={(event) => toggleFollowUps(event.target.checked)}
            />
            Ask me follow-up questions first, up to {FOLLOW_UPS}, as an interviewer would
          </label>
          <ErrorNote error={answer.error} />
        </form>
      ) : (
        <div className="stack-tight">
          <span className="eyebrow">Your answer</span>
          <blockquote className="your-answer">{text}</blockquote>
          {response.data && (
            <Exchange id={responseId} question={question} response={response.data} />
          )}
          {!response.data && <Reading />}
          <ErrorNote error={response.error} />
        </div>
      )}
    </div>
  );
}

function Reading() {
  return (
    <AlfredSays>
      <p className="alfred-line thinking">
        <SpinnerIcon /> Reading your answer…
      </p>
    </AlfredSays>
  );
}

/** Everything after the first answer: the follow-ups and replies so far, then whichever
 * comes next: a reply to write, Alfred reading, an error to retry, or the feedback. */
function Exchange({
  id,
  question,
  response,
}: {
  id: string;
  question: InterviewQuestion;
  response: ResponseOut;
}) {
  const next = useContinueResponse(id);
  const [reply, setReply] = useState("");

  function send(event: FormEvent) {
    event.preventDefault();
    if (!reply.trim()) return;
    next.mutate({ action: "reply", text: reply }, { onSuccess: () => setReply("") });
  }

  return (
    <>
      {response.follow_ups.map((asked, n) => (
        <div key={n} className="stack-tight follow-up">
          <AlfredSays>
            <span className="eyebrow">Follow-up {n + 1}</span>
            <p className="alfred-line">{asked.question}</p>
          </AlfredSays>
          {asked.answer !== null && (
            <>
              <span className="eyebrow">Your reply</span>
              <blockquote className="your-answer">{asked.answer}</blockquote>
            </>
          )}
        </div>
      ))}

      {response.status === "asked" ? (
        <form className="stack-tight" onSubmit={send}>
          <label htmlFor="reply" className="visually-hidden">
            Your reply
          </label>
          <textarea
            id="reply"
            className="text-input answer-input reply-input"
            placeholder="Reply as you would out loud."
            value={reply}
            autoFocus
            onChange={(event) => setReply(event.target.value)}
          />
          <div className="row">
            <span className="small muted mono">{replyNote(reply)}</span>
            <div className="actions">
              <button
                type="button"
                className="link-button quiet"
                disabled={next.isPending}
                onClick={() => next.mutate({ action: "finish" })}
              >
                Skip to feedback
              </button>
              <button
                type="submit"
                className="button button-primary"
                disabled={!reply.trim() || next.isPending}
              >
                {next.isPending ? "Sending…" : "Reply"}
              </button>
            </div>
          </div>
        </form>
      ) : response.status === "failed" ? (
        <div className="stack-tight">
          <p className="error" role="alert">
            {response.error}
          </p>
          <div>
            <button
              type="button"
              className="button button-small"
              disabled={next.isPending}
              onClick={() => next.mutate({ action: "retry" })}
            >
              Try again
            </button>
          </div>
        </div>
      ) : response.feedback ? (
        <Feedback question={question} feedback={response.feedback} />
      ) : (
        <Reading />
      )}
      <ErrorNote error={next.error} />
    </>
  );
}

function Feedback({ question, feedback }: { question: InterviewQuestion; feedback: FeedbackOut }) {
  const covered = feedback.covered.filter(Boolean).length;
  return (
    <div className="feedback">
      <AlfredSays>
        <p role="status" className={`verdict rating-${feedback.rating}`}>
          {RATING_LABELS[feedback.rating]}
        </p>
        <p className="alfred-line">
          You covered {covered} of {question.key_points.length} key points.
        </p>
      </AlfredSays>

      <section className="stack-tight">
        <span className="eyebrow">What a strong answer covers</span>
        <ul className="points">
          {question.key_points.map((point, i) => (
            <li key={point} className="point">
              {feedback.covered[i] ? (
                <CheckIcon label="Covered" size={18} />
              ) : (
                <CrossIcon label="Missing" size={18} />
              )}
              <span>{point}</span>
            </li>
          ))}
        </ul>
      </section>

      <Notes title="What worked" items={feedback.went_well} />
      <Notes title="To improve" items={feedback.to_improve} />

      {feedback.stronger_answer && (
        <section className="stack-tight">
          <span className="eyebrow">A stronger version, from your own facts</span>
          <blockquote className="stronger-answer">{feedback.stronger_answer}</blockquote>
        </section>
      )}
      {feedback.notes.map((note) => (
        <p key={note} className="small caution">
          {note}
        </p>
      ))}

      <div className="source">
        <span className="eyebrow">Where I found it · {describeSource(question.source)}</span>
        <blockquote>“{question.source.quote}”</blockquote>
      </div>
    </div>
  );
}

function Notes({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <section className="stack-tight">
      <span className="eyebrow">{title}</span>
      <ul className="notes">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

function Summary({
  set,
  questions,
  outcomes,
  onRetake,
}: {
  set: SetDetail;
  questions: InterviewQuestion[];
  outcomes: Record<string, Outcome>;
  onRetake: () => void;
}) {
  const results = questions.map((q) => outcomes[q.id] ?? "skipped");
  const refresh = useRefreshSet(set.id);
  // The ratings just given become each question's "last time" for a retake.
  useEffect(() => {
    void refresh();
  }, []); // once, when the round ends
  return (
    <div className="reading stack">
      <div className="card card-pad stack score-card">
        <div>
          <span className="eyebrow">round complete</span>
          <h1>{set.name}</h1>
        </div>
        <AlfredSays>
          <p className="alfred-line">{roundRemark(results)}</p>
        </AlfredSays>
        <div className="actions">
          <button type="button" className="button" onClick={onRetake}>
            Retake this round
          </button>
          <Link to={spacePath(set.space_kind, set.space_id)} className="button button-primary">
            Back to {set.space_name}
          </Link>
        </div>
      </div>
      <div className="card list">
        {questions.map((question, i) => (
          <div key={question.id} className="list-row">
            <div className="list-main">
              <span className="small muted">{KIND_LABELS[question.kind]}</span>
              <span className="list-title">{question.question}</span>
            </div>
            <div className="list-side">
              <OutcomePill outcome={results[i]!} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function OutcomePill({ outcome }: { outcome: Outcome }) {
  switch (outcome) {
    case "strong":
      return <Pill tone="good">Strong</Pill>;
    case "solid":
      return <Pill tone="wait">Solid</Pill>;
    case "needs_work":
      return <Pill tone="bad">Needs work</Pill>;
    case "skipped":
      return <span className="muted small">Skipped</span>;
  }
}
