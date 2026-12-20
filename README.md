# Alfred

Alfred is a study and interview-prep assistant that runs on your own machine.

![Alfred's home page: today's plan in the center, with progress, activity and weak spots around it](docs/home.png)

**From your own course material.** Upload lecture slides, PDFs, Word documents or scanned
handouts, and Alfred writes practice sets: multiple-choice and true/false quizzes, each with an
answer key, an explanation, a difficulty level and the exact page and quote it came from.

**For interviews.**

- Four built-in tracks (AI engineering, ML fundamentals, software engineering, system design)
  with notes and a bank of about 300 checked questions. These are free to use.
- Coding problems that run in the browser against hidden tests, with a speed test and an
  optional review of your code.
- Mock system design interviews with a scorecard per stage.
- "About you" rounds: questions about your own projects, with follow-ups and feedback.
- A full interview: coding, design and your own work back to back, on a clock, with one report.

Questions you answer come back on a schedule: sooner when missed, later each time you get them
right. The home page turns that into a short plan for the day.

## How it works

```
upload ─▶ ingest ─▶ topic map ─▶ generate ─▶ check ─▶ verify ─▶ quiz ─▶ track mistakes
          (PDF,      (per         (schema-     (code:     (LLM:
          PPTX,      document)    validated    quotes,    answers
          DOCX,                   JSON)        options)   independently)
          OCR)
```

1. **Ingest:** every file format is normalized into the same page-anchored document structure,
   so everything downstream is format-agnostic.
2. **Topic map:** a fixed list of topics per document, so questions are tagged consistently and
   mistakes can be tracked per topic.
3. **Generate:** questions are produced as JSON validated against Pydantic models, never parsed
   from free text.
4. **Check:** deterministic code verifies that each cited quote actually appears on the cited page
   and that options are well-formed.
5. **Verify:** a second model call answers each question from the cited page alone; questions
   whose answer key it cannot confirm are regenerated.

## Tech stack

Python 3.13 · Pydantic · Claude API · FastAPI · PostgreSQL · React + TypeScript · Docker

## Running it

Requires Docker and an Anthropic API key. The built-in question banks and the coding problems
cost nothing to use. Reading a file and writing new questions call the Claude API, which costs
money: roughly 5 to 50 cents per lecture. Feedback, mock interviews and code reviews cost about
a cent or less each, and the app shows the cost next to every button that spends credit.

```bash
export ANTHROPIC_API_KEY=...     # or put it in a .env file here
docker compose up --build        # then open http://localhost:8000
```

This starts Postgres, the API (which also serves the web page) and the background worker.
There are no accounts yet, so it is reachable from your own machine only. Your courses are
kept in Docker volumes; `docker compose down -v` deletes them.

## Development

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync                          # create .venv and install dependencies
uv sync --extra docling          # optional: the docling ingestion engine (PyTorch, CPU-only)
uv run pre-commit install        # run lint and safety checks on every commit
cp .env.example .env             # then add your Anthropic API key
uv run pytest                    # tests
uv run ruff check . && uv run pyright
```

### Running the web API from source

The web app has two backend processes: the API, which stores uploads and queues work, and a worker,
which parses files and writes questions in the background. Both need Postgres.

```bash
docker compose up -d db          # only Postgres, on localhost
uv run alembic upgrade head      # create or update the tables
uv run alfred drills             # load the built-in notes, question banks, interview and coding problems
uv run alfred serve --reload     # the API, on http://127.0.0.1:8000 (docs at /docs)
uv run alfred worker             # in a second terminal
```

There are no accounts yet, so the API listens on localhost only.

### Running the frontend

Requires Node 24. With the API and the worker running:

```bash
cd web
npm install
npm run dev                      # http://localhost:5173, forwards /api to the API
npm test                         # tests
npm run typecheck && npm run format:check
npm run api:types                # after changing the API: regenerate src/api/schema.d.ts
```

To run the web tests against Postgres instead of SQLite:

```bash
docker compose exec db createdb -U alfred alfred_test   # once
ALFRED_TEST_DATABASE_URL=postgresql+psycopg://alfred:alfred@localhost:5432/alfred_test \
  uv run pytest tests/web
```

Course materials go in `data/private/`, which is git-ignored. A pre-commit hook blocks
committing PDF, PPTX and DOCX files anywhere else.

## Academic integrity

Alfred is a study tool for practicing on your own course materials. It is not meant for graded
work, and its output should not be submitted as such.
