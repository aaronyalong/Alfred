"""Mock system design interviews: an interviewer chat through fixed stages, then a scorecard.

Problems are written ahead of time, like the question banks: `interviews.toml` in a track's
folder. Each has a prompt the candidate sees and a brief only the interviewer and the scorer
see: the facts to give when asked (scale, scope) and what a strong answer covers.
"""

import tomllib
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from alfred.questions import Rating


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Stage(StrEnum):
    """The stages of a design interview, in order. An interview only ever moves forward."""

    REQUIREMENTS = "requirements"
    ESTIMATES = "estimates"
    API = "api"
    DATA_MODEL = "data_model"
    HIGH_LEVEL = "high_level"
    DEEP_DIVES = "deep_dives"
    TRADEOFFS = "tradeoffs"

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def next(self) -> "Stage | None":
        stages = list(Stage)
        n = stages.index(self)
        return stages[n + 1] if n + 1 < len(stages) else None


_LABELS = {
    Stage.REQUIREMENTS: "Requirements",
    Stage.ESTIMATES: "Estimates",
    Stage.API: "API",
    Stage.DATA_MODEL: "Data model",
    Stage.HIGH_LEVEL: "High-level design",
    Stage.DEEP_DIVES: "Deep dives",
    Stage.TRADEOFFS: "Trade-offs",
}


class Role(StrEnum):
    INTERVIEWER = "interviewer"
    CANDIDATE = "candidate"


@dataclass(frozen=True)
class Turn:
    role: Role
    stage: Stage  # the stage the message belongs to
    text: str


class Problem(_Frozen):
    id: str
    title: str  # "A URL shortener"
    prompt: str  # what the candidate is told at the start
    brief: str  # for the interviewer and the scorer only


class StageRating(StrEnum):
    STRONG = "strong"
    SOLID = "solid"
    NEEDS_WORK = "needs_work"
    NOT_REACHED = "not_reached"  # the interview ended before the candidate got there


class Point(_Frozen):
    text: str
    quote: str  # the candidate's own words that show it, checked against the transcript


class StageScore(_Frozen):
    stage: Stage
    rating: StageRating
    went_well: tuple[Point, ...]
    to_improve: tuple[str, ...]


class Scorecard(_Frozen):
    overall: Rating
    summary: str
    stages: tuple[StageScore, ...]  # one per stage, in order
    focus_next: tuple[str, ...]
    notes: tuple[str, ...] = ()  # about the scorecard itself, shown to the candidate


def opening(problem: Problem) -> str:
    """The interviewer's first message: the problem, then the first stage. No model call."""
    return (
        f"{problem.prompt.strip()}\n\nLet's start with the requirements. "
        "What would you like to know before you design anything?"
    )


class ProblemError(Exception):
    """An interviews.toml file breaks a rule. The message lists every problem found."""


def read_problems(path: Path) -> tuple[Problem, ...]:
    """A track's interview problems, or none if it has no interviews.toml."""
    if not path.exists():
        return ()
    entries: list[dict[str, Any]] = tomllib.loads(path.read_text(encoding="utf-8"))["problems"]
    problems: list[Problem] = []
    errors: list[str] = []
    for n, entry in enumerate(entries, 1):
        try:
            problem = Problem.model_validate(entry)
        except ValidationError as e:
            errors.append(f"{path.name}: problem {n}: {e.errors()[0]['msg']}")
            continue
        if not all(v.strip() for v in (problem.id, problem.title, problem.prompt, problem.brief)):
            errors.append(f"{path.name} {problem.id or n}: a field is empty")
        problems.append(problem)
    ids = [p.id for p in problems]
    errors += [f"{path.name}: id {i} is used twice" for i in sorted(set(ids)) if ids.count(i) > 1]
    if errors:
        raise ProblemError("\n".join(errors))
    return tuple(problems)
