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
