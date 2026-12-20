import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import type { AttemptOut, Given, Question, SetDetail } from "../api/client";
import { isPending, useFlagQuestion, usePracticeSet, useSubmitAttempt } from "../api/hooks";
import { scoreRemark } from "../alfred";
import { newSetPath, spacePath } from "../paths";
import { InterviewRound } from "./InterviewRound";
import { AlfredCore, AlfredSays } from "../components/Alfred";
import { AskAlfred } from "../components/AskAlfred";
import { CheckIcon, CrossIcon, FlagIcon, PendingIcon, SpinnerIcon } from "../components/icons";
import { ErrorNote, Loading } from "../components/Status";
import { useTitle } from "../title";
import {
  BLOOM_LABELS,
  correctOption,
  describeAnswer,
  describeSource,
  isCorrect,
  optionsOf,
  percent,
  plural,
  isQuiz,
  progressPercent,
} from "../quiz";

/** One practice set: waiting for it, taking it, then its results. */
export function SetPage() {
  const { setId = "" } = useParams();
  const set = usePracticeSet(setId);
  useTitle(set.data && `${set.data.name} · ${set.data.space_name}`);

  if (!set.data) return <Loading error={set.error} />;
  if (isPending(set.data)) return <Generating set={set.data} />;
  if (set.data.status === "failed" || set.data.items.length === 0) {
    return <Failed set={set.data} />;
  }
  if (set.data.format === "interview") return <InterviewRound set={set.data} />;
  return <Quiz set={set.data} questions={set.data.items.filter(isQuiz)} />;
}

function Generating({ set }: { set: SetDetail }) {
  const steps = [
    "Waiting for a free worker",
    `Writing ${plural(set.count, "question")}`,
    "Checking every source quote against its page",
  ];
  const active = set.status === "queued" ? 0 : 1;

  return (
    <div className="card progress-card">
      <div style={{ alignSelf: "center" }}>
        <AlfredCore size={150} />
      </div>
      <div>
        <h1>Building your practice set</h1>
        <p className="subtitle">I'm writing it in the background, so you can leave this page.</p>
      </div>
      <ol className="steps">
        {steps.map((label, i) => (
          <li key={label} className={i > active ? "step pending" : "step"}>
            {i < active ? <CheckIcon /> : i === active ? <SpinnerIcon /> : <PendingIcon />}
            <span>{label}</span>
          </li>
        ))}
      </ol>
      <Link to={spacePath(set.space_kind, set.space_id)}>Back to {set.space_name}</Link>
    </div>
  );
}

function Failed({ set }: { set: SetDetail }) {
  return (
    <div className="card progress-card">
      <h1>This practice set couldn't be built</h1>
      <p className="notice" role="alert">
        {set.error ?? "No questions were written."}
      </p>
      <div className="row" style={{ justifyContent: "flex-start" }}>
        <Link to={newSetPath(set.space_kind, set.space_id)} className="button button-primary">
          Try again
        </Link>
        <Link to={spacePath(set.space_kind, set.space_id)}>Back to {set.space_name}</Link>
      </div>
    </div>
  );
}

function Quiz({ set, questions }: { set: SetDetail; questions: Question[] }) {
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, Given>>({});
  const submit = useSubmitAttempt(set);
  const total = questions.length;
  const question = questions[index];

  function restart() {
    submit.reset();
    setAnswers({});
    setIndex(0);
  }

  if (submit.data) {
    return <Results set={set} questions={questions} attempt={submit.data} onRetake={restart} />;
  }
  if (!question) return null;

  const given = answers[question.id];
  const answered = given !== undefined;
  const last = index === total - 1;

  return (
    <div className="reading stack-tight">
      {/* The page's name, for screen readers: on screen it is the line above the progress bar. */}
      <h1 className="visually-hidden">{set.name}</h1>
      <div className="quiz-top">
        <div className="row small muted mono">
          <span>
            Question {index + 1} of {total}
          </span>
          <span>
            {set.space_name} / {set.name}
          </span>
        </div>
        {/* One segment per question: green right, orange wrong, white the current one. */}
        <div
          className="segments"
          role="progressbar"
          aria-label="Progress"
          aria-valuenow={progressPercent(index, answered, total)}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          {questions.map((item, i) => (
            <span key={item.id} className={segmentClass(item, answers[item.id], i === index)} />
          ))}
        </div>
      </div>

      <div className="card question-card">
        <div className="chips">
          <span className="chip chip-accent">{BLOOM_LABELS[question.bloom]}</span>
          {question.topics.map((topic) => (
            <span key={topic} className="chip">
              {topic}
            </span>
          ))}
        </div>
        <h2 className="stem">{question.question}</h2>
        <div className="options">
          {optionsOf(question).map((option) => {
            const right = answered && option.value === question.answer;
            const wrong = answered && option.value === given && !right;
            return (
              <button
                key={option.letter}
                type="button"
                className={right ? "option right" : wrong ? "option wrong" : "option"}
                disabled={answered}
                onClick={() => setAnswers({ ...answers, [question.id]: option.value })}
              >
                <span className="option-badge">{option.letter}</span>
                <span>{option.text}</span>
              </button>
            );
          })}
        </div>

        {answered && (
          <div className="feedback">
            <AlfredSays>
              <Verdict question={question} given={given} />
              <p className="alfred-line">{question.explanation}</p>
            </AlfredSays>
            <div className="source">
              <span className="eyebrow">Where I found it · {describeSource(question.source)}</span>
              <blockquote>“{question.source.quote}”</blockquote>
            </div>
            <AskAlfred key={question.id} questionId={question.id} />
            <div className="row">
              <FlagButton setId={set.id} question={question} />
              <button
                type="button"
                className="button button-primary"
                disabled={submit.isPending}
                onClick={() => (last ? submit.mutate(answers) : setIndex(index + 1))}
              >
                {!last ? "Next question" : submit.isPending ? "Saving…" : "See results"}
              </button>
            </div>
            <ErrorNote error={submit.error} />
          </div>
        )}
      </div>
    </div>
  );
}

function segmentClass(question: Question, given: Given | undefined, current: boolean): string {
  if (given === undefined) return current ? "segment current" : "segment";
  return isCorrect(question, given) ? "segment right" : "segment wrong";
}

function Verdict({ question, given }: { question: Question; given: Given }) {
  // Announced, so a screen reader user hears the outcome without looking for it.
  if (isCorrect(question, given)) {
    return (
      <div className="verdict good" role="status">
        Correct
      </div>
    );
  }
  const answer = correctOption(question);
  return (
    <div className="verdict bad" role="status">
      Not quite. The answer is{" "}
      {question.type === "multiple_choice" ? answer.letter : answer.text.toLowerCase()}.
    </div>
  );
}

function FlagButton({ setId, question }: { setId: string; question: Question }) {
  const flag = useFlagQuestion(setId);
  return (
    <button
      type="button"
      className="link-button quiet"
      aria-pressed={question.flagged}
      disabled={flag.isPending}
      onClick={() => flag.mutate({ questionId: question.id, flagged: !question.flagged })}
    >
      <FlagIcon />
      <span>{question.flagged ? "Reported. Undo" : "Report a problem with this question"}</span>
    </button>
  );
}

function Results({
  set,
  questions,
  attempt,
  onRetake,
}: {
  set: SetDetail;
  questions: Question[];
  attempt: AttemptOut;
  onRetake: () => void;
}) {
  // The server's grading is what counts, not what the browser worked out.
  const graded = new Map(attempt.answers.map((a) => [a.question_id, a]));

  return (
    <div className="reading stack">
      <div className="card card-pad stack score-card">
        <div className="row">
          <div>
            <span className="eyebrow">your score</span>
            <div className="score">
              {attempt.correct} / {attempt.total}{" "}
              <span className="score-percent">{percent(attempt.correct, attempt.total)}</span>
            </div>
          </div>
          <div className="list-side">
            <button type="button" className="button" onClick={onRetake}>
              Take it again
            </button>
            <Link to={newSetPath(set.space_kind, set.space_id)} className="button button-primary">
              New practice set
            </Link>
          </div>
        </div>
        <AlfredSays>
          <p className="alfred-line">{scoreRemark(attempt.correct, attempt.total)}</p>
        </AlfredSays>
      </div>

      <div className="card list">
        {questions.map((question) => {
          const answer = graded.get(question.id);
          const correct = answer?.correct ?? false;
          return (
            <div key={question.id} className="result-row">
              <div className="result-icon">
                {correct ? (
                  <CheckIcon label="Correct" size={22} />
                ) : (
                  <CrossIcon label="Incorrect" size={22} />
                )}
              </div>
              <div className="result-body">
                <strong>{question.question}</strong>
                <span>Your answer: {describeAnswer(question, answer?.given)}</span>
                {!correct && (
                  <span className="good-text">
                    Correct answer: {describeAnswer(question, question.answer)}
                  </span>
                )}
                <span className="small muted">
                  {describeSource(question.source)}
                  {question.topics.length > 0 && ` · ${question.topics.join(", ")}`}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      <Link to={spacePath(set.space_kind, set.space_id)}>Back to {set.space_name}</Link>
    </div>
  );
}
