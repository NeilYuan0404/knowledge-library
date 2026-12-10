# knowledge-library

A minimal FastAPI application template.

## Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Run

```bash
uvicorn app.main:app --reload
```

The server listens on http://127.0.0.1:8000.

- Health check: http://127.0.0.1:8000/health
- Interactive docs: http://127.0.0.1:8000/docs

## Configuration

Settings come from environment variables. Both have defaults, so the app runs without a `.env` file.

| Variable | Default | Description |
| --- | --- | --- |
| `APP_NAME` | `knowledge-library` | Title shown in the API docs |
| `APP_DEBUG` | `false` | Enable FastAPI debug mode |

## Test

```bash
pytest
```

## Official full-stack template

The FastAPI docs' project template is vendored, unchanged, at `full-stack-fastapi-template/`.

- Upstream: https://github.com/fastapi/full-stack-fastapi-template
- Ref: `master` at `a79cf1cd4c4b3884b24a9361844726736ae423fb` (2026-12-05 11:27 UTC)

The latest release tag, `0.12.0` (`84c5a9e11a9e58262599e3d772f5386924e02ca7`), is an older commit. This copy follows the default branch, which is what GitHub's "Use this template" uses.

That directory is a full project (FastAPI backend, React frontend, Docker Compose). Follow its own README from inside the directory. The small app at this repository root is separate.
