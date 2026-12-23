# Knowledge Library

An internal knowledge library for one company. Users publish Documents into Workspaces and ask questions that are answered only from the Documents they are allowed to read. Each answer cites the Documents it used, and admits when none of them apply.

This repository is a full-stack application: FastAPI, PostgreSQL with pgvector, and a React UI served on the same origin as the API.

## What it does

- An Administrator adds Users, creates Workspaces, and manages membership. There is no self-registration.
- A User publishes Markdown, or uploads a PDF or `.docx`, into a Workspace they belong to.
- Colleagues in that Workspace can read the Document. An Administrator can read and maintain every Document.
- A User asks a question in a private Conversation. Retrieval stays inside the Documents that User can currently read.
- The answer cites specific Documents by title. A follow-up can continue the same Conversation. Nobody else, including an Administrator, can open it.

Domain terms are defined in [GLOSSARY.md](./GLOSSARY.md). Access rules are recorded in [docs/adr/](./docs/adr/).

## Demo path

Use two Users in different Workspaces.

1. Sign in as the first Administrator (`FIRST_SUPERUSER` in `.env`).
2. Create Users `alice` and `bob`, and Workspaces `finance` and `eng`. Add Alice to `finance` and Bob to `eng`.
3. Sign in as Alice and publish a Markdown Document, for example title `Leave policy`, body `Everyone gets 15 days off.`
4. Ask `How many days off do I get?` The answer should cite `Leave policy`.
5. Ask a question the readable Documents do not cover. The Conversation should refuse, with no citations.
6. Sign in as Bob and ask the same leave question. Retrieval must not use Alice's Document.

Uploaded PDF and `.docx` files follow the same publish, read, and ask path. A scan with no extractable text can be opened, and Conversations do not answer from it.

## Permission-aware retrieval

Who can read a Document is decided by Workspace membership, and for an Administrator by the Administrator role. That rule is a SQL predicate, `readable_by`, used by list, read, and retrieval queries.

Retrieval embeds the question, then ranks chunks only after the readable set is narrowed:

1. Keep chunks whose Document the asker can read right now.
2. Keep chunks indexed with the current chunking and embedding model.
3. Rank by cosine distance and keep at most `ANSWER_MAX_CHUNKS` passages above `ANSWER_MIN_SIMILARITY`.
4. Ask the model only with those passages. The model cites sources by index; the application maps each index back to a Document id and title.
5. If nothing is similar enough, or the model cites nothing, the answer is a refusal and the model is not asked when retrieval is empty.

A Document the asker cannot read is never loaded for retrieval and never sent to the model. Losing Workspace membership removes that Document from later answers. Earlier Conversation turns that used a now-unreadable Document stay visible to their owner, and are left out of later model calls.

Implementation: [`backend/app/documents.py`](./backend/app/documents.py) (`readable_by`), [`backend/app/retrieval.py`](./backend/app/retrieval.py), [`backend/app/conversations.py`](./backend/app/conversations.py).

## Architecture

```text
Browser (React)
    │  same origin
    ▼
FastAPI  ── serves the built frontend and /api/v1
    │
    ├── PostgreSQL + pgvector
    │     Users, Workspaces, Documents, upload bytes,
    │     chunk embeddings, private Conversations
    │
    └── Model provider (MODEL_PROVIDER)
          openai  → embeddings and answers
          fake    → offline stand-ins for development and tests
```

Publishing or editing a Document writes its chunks in the same transaction as the Document. Upload bytes live in a separate table and are loaded only when someone opens the original file. `scripts/prestart.sh` applies migrations, creates the first Administrator, and indexes Documents that still need it.

The production model choice is [ADR 0003](./docs/adr/0003-openai-for-embeddings-and-answers.md): OpenAI `text-embedding-3-small` and `gpt-5.4-mini`. `OPENAI_BASE_URL` can point at another OpenAI-compatible host.

## Tech stack

| Layer | Choice |
| --- | --- |
| API | FastAPI, SQLModel, Pydantic, Alembic |
| Data | PostgreSQL 18, pgvector |
| Auth | JWT sessions, Argon2 / bcrypt password hashing |
| Answers | OpenAI embeddings and chat, or offline fakes |
| UI | React, TypeScript, Vite, TanStack Router, TanStack Query, Tailwind CSS, shadcn/ui |
| Uploads | PDF and `.docx` text extraction |
| Tests | Pytest, Playwright |
| Local runtime | Docker Compose (`pgvector/pgvector:pg18`, Mailpit) |

## Screenshots

Signed-in home, with readable Documents:

![Signed-in home](docs/mvp-acceptance/screenshots/02-signed-in.png)

A colleague reading a published Document:

![Colleague reading a Document](docs/mvp-acceptance/screenshots/19-colleague-reading.png)

An answer that cites the Document it used:

![Answer with a Document citation](docs/mvp-acceptance/screenshots/28-answer-citation.png)

An answer drawn from an uploaded PDF:

![PDF handbook answer](docs/mvp-acceptance/screenshots/compatible-answer-handbook.pdf.png)

A refusal when no readable Document supports the question:

![Refusal with no citations](docs/mvp-acceptance/screenshots/30-refusal.png)

More acceptance screenshots: [docs/mvp-acceptance/screenshots.md](./docs/mvp-acceptance/screenshots.md).

## Quick start

Requirements: [Docker](https://docs.docker.com/), [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh/).

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env
docker compose up -d db mailpit
```

From `backend/`:

```bash
uv sync
uv run bash scripts/prestart.sh
uv run fastapi dev
```

From the repository root, in another terminal:

```bash
bun install
bun run dev
```

| Service | URL |
| --- | --- |
| UI | http://localhost:5173 |
| API | http://localhost:8000 |
| OpenAPI docs | http://localhost:8000/docs |
| Mailpit | http://localhost:8025 |

`.env.example` sets `MODEL_PROVIDER=fake`. Those stand-ins quote retrieved passages and need no API key. For real answers, set `MODEL_PROVIDER=openai` and `OPENAI_API_KEY`, then run `uv run python -m app.index_documents` from `backend/`.

The first Administrator is created from `FIRST_SUPERUSER` and `FIRST_SUPERUSER_PASSWORD`. Sign in with that email and password.

To run the built UI from FastAPI, or the full Compose stack, see [development.md](./development.md).

## Tests

Backend, from `backend/`:

```bash
uv run bash scripts/test.sh
```

The backend tests always use the offline fakes.

Playwright, from the repository root, with the API already running:

```bash
bun run --filter frontend test
```

That script runs `bunx playwright test`. GitHub Actions runs the same suite with:

```bash
docker compose run --rm playwright bunx playwright test
```

GitHub Actions runs backend tests, Playwright, a Compose smoke build, pre-commit, and zizmor.

## Documentation

| Doc | Contents |
| --- | --- |
| [development.md](./development.md) | Local workflow, Compose, `.env` |
| [backend/README.md](./backend/README.md) | Accounts, indexing, Conversations, migrations |
| [frontend/README.md](./frontend/README.md) | Frontend development |
| [deployment.md](./deployment.md) | FastAPI Cloud |
| [deployment-docker-compose.md](./deployment-docker-compose.md) | Self-hosted Compose with Traefik |
| [docs/adr/](./docs/adr/) | Organization, Administrator access, model provider |
| [docs/mvp-acceptance/](./docs/mvp-acceptance/) | MVP acceptance notes and screenshots |

## Current status

The library path is implemented: accounts, Workspaces, Documents, permission-aware retrieval, citations, refusals, and private Conversations.

The restyle is on main.

Still open:

- Production sign-off for the ADR OpenAI endpoint, a real corpus reindex, and `ANSWER_MIN_SIMILARITY` on that corpus is unfinished. Local runs have used an OpenAI-compatible host.

## License

MIT. See [LICENSE](./LICENSE).

The application started from the [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template). Template release notes remain in [release-notes.md](./release-notes.md).
