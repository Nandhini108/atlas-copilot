# Atlas Copilot

Atlas Copilot is an evolving enterprise support-and-knowledge copilot built
through a 20-day Python-to-agentic-AI program. The Day 1 foundation provides a
reproducible Python environment and a runnable command-line entrypoint.

## Prerequisites

- Python 3.13
- [uv](https://docs.astral.sh/uv/)
- Git

## Setup

Clone the repository, enter it, and create/sync the environment:

```powershell
git clone <repository-url>
cd atlas-copilot
uv sync --locked
```

The `.python-version` file pins the local interpreter to Python 3.13.
`uv.lock` pins dependency resolution for reproducible installs.

## Run

Display the CLI version:

```powershell
uv run atlas --version
```

Expected output:

```text
atlas 0.1.0
```

## Test and lint

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

Pytest runs with an 80% minimum coverage requirement.

## Domain models

The `atlas_copilot.models` package contains typed `Ticket`, `Document`, `Answer`,
and `AgentRun` models. Invalid domain values raise specific errors defined in
`atlas_copilot.errors`.

## Day 3 ingestion

The `atlas_copilot.ingestion` package loads Markdown knowledge articles, CSV
ticket exports, and paginated ticket API responses. Pydantic validates external
records at the boundary, existing domain models are preserved, and all accepted
items are normalized to `CorpusRecord`.

The asynchronous FastAPI service is available at
`atlas_copilot.api.main:app`. It exposes `/health`, `/ingest`, `/documents`, and
the generated OpenAPI document at `/openapi.json`; interactive API docs are at
`/docs`.

Install the ingestion dependencies and prepare local configuration:

```powershell
uv sync
Copy-Item .env.example .env
```

Set `ATLAS_API_BASE_URL` and, when required by the service,
`ATLAS_API_TOKEN` in `.env` or the process environment. `.env` is ignored by
Git; never commit real tokens. Configuration values include API timeout,
retry count, and maximum accepted reject rate.

Example:

```python
from pathlib import Path

from atlas_copilot.ingestion import ApiSource, CsvSource, MarkdownSource, run
from atlas_copilot.ingestion.settings import IngestSettings, create_api_client

settings = IngestSettings()
with create_api_client(settings) as client:
    report = run(
        [
            MarkdownSource(Path("data/kb")),
            CsvSource(Path("data/tickets.csv")),
            ApiSource(client, tries=settings.api_retries + 1),
        ],
        Path("data/corpus"),
        settings=settings,
    )
```

The run writes `report.json` and `rejects.jsonl` for diagnostics, and writes
`corpus.jsonl` only when the API pagination completed and the reject-rate gate
passed. The report's `publishable` flag must be true before downstream use; a
failed run removes any stale corpus file at the output path. Invalid records are
logged and recorded without echoing their contents; transient API failures use
bounded retries and `Retry-After`, while other HTTP client errors fail
immediately. A partial API run reports its failed page and does not publish the
corpus.

## Day 4 API service

Start the API locally:

```powershell
uv run uvicorn atlas_copilot.api.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the interactive API documentation, or
check health with `Invoke-RestMethod http://127.0.0.1:8000/health`. Trigger the
configured Markdown, CSV, and mock REST sources with:

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/ingest `
  -ContentType 'application/json' `
  -Body '{"sources":["markdown","csv","api"],"api_items":30}'
```

The source paths are server-side settings (`ATLAS_MARKDOWN_PATH` and
`ATLAS_CSV_PATH`); clients do not submit filesystem paths or tokens. The mock
upstream returns ticket records from `/items/{id}`, includes a retryable 429,
and deliberately returns one malformed ticket. The API uses a shared async
HTTP client, bounded ingestion and upstream concurrency, and publishes accepted
records in its in-memory document store. The store resets when the process
restarts.

The committed `openapi.json` is checked against FastAPI's generated schema in
the test suite. If an API contract changes, regenerate it with:

```powershell
uv run python -c "import json; from pathlib import Path; from atlas_copilot.api.main import app; Path('openapi.json').write_text(json.dumps(app.openapi(), indent=2) + '\n', encoding='utf-8')"
```

## Day 5 structured ticket summaries

Configure `ATLAS_LLM_API_KEY` in the ignored `.env` file or deployment
environment to enable `POST /summarize`. The endpoint accepts exactly one of
`{"text":"..."}` or `{"document_id":"ticket:..."}` and returns validated
severity, category, entities, summary, and per-request token/cost telemetry.
Model credentials are optional at startup; without them the endpoint returns
503 while the rest of the API remains available.

The configured provider uses the OpenAI-compatible chat-completions API.
`ATLAS_LLM_BASE_URL` can select another compatible service. The default price settings are for `gpt-4o-mini`; if changing models, set
`ATLAS_LLM_PRICING_MODEL` to match `ATLAS_LLM_MODEL` and update both price
settings. Startup rejects mismatched model/pricing labels.
Calls have a 30-second timeout, at most three schema-correction attempts, a
per-call cost ceiling, and a process-lifetime budget. Provider failures with
unknown billing are charged at the reserved worst-case amount. Telemetry is
appended to `data/telemetry.jsonl` and deliberately excludes prompts and ticket
text. All LLM behavior can be tested offline using the scripted fake provider.

## Day 6 React web client

The typed React client lives in `web/` and uses Vite, TypeScript, Tailwind CSS,
and Vitest. Install Node.js 22.12+ and npm, then run:

```powershell
Set-Location web
npm ci
npm run dev
```

Run frontend checks with `npm test`, `npm run lint`, and `npm run build`. The
shared component library is in `web/src/components/ui`; its typed buttons,
badges, cards, message bubbles, skeletons, empty states, modal, and toast
provider are composable building blocks. Atlas colour, spacing, typography,
and surface tokens are defined as Tailwind theme tokens in `web/src/index.css`.

Build and run the container from the repository root:

```powershell
docker build -t atlas-copilot-api:day4 .
docker run --rm -p 8000:8000 -v "${PWD}/data:/app/data" atlas-copilot-api:day4
```

In another terminal, confirm `http://127.0.0.1:8000/health` responds. The data
directory is excluded from the image; mount it only when the container needs
the local Markdown and CSV sources. Keep `.env` out of the image and pass any
runtime secrets through your deployment environment.

## Project layout

```text
atlas-copilot/
├── src/atlas_copilot/
│   ├── api/         # HTTP API and application endpoints
│   ├── ingestion/   # Markdown, CSV, and REST ingestion pipeline
│   ├── models/      # Typed domain and data models
│   ├── agents/      # Agent implementations and orchestration
│   └── cli.py       # Command-line entrypoint
├── tests/           # Automated tests
├── pyproject.toml   # Package, tool, and dependency configuration
└── uv.lock          # Resolved reproducible dependency versions
```

This structure is a placeholder for the first increment. API, ingestion,
domain models, and agent capabilities will be filled in on later days.
