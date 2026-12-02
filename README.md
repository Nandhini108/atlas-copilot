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

## Project layout

```text
atlas-copilot/
├── src/atlas_copilot/
│   ├── api/         # HTTP API and application endpoints
│   ├── ingestion/   # Ticket and document ingestion
│   ├── models/      # Typed domain and data models
│   ├── agents/      # Agent implementations and orchestration
│   └── cli.py       # Command-line entrypoint
├── tests/           # Automated tests
├── pyproject.toml   # Package, tool, and dependency configuration
└── uv.lock          # Resolved reproducible dependency versions
```

This structure is a placeholder for the first increment. API, ingestion,
domain models, and agent capabilities will be filled in on later days.
