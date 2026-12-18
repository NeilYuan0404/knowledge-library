# FastAPI Project - Backend

## Requirements

* [Docker](https://www.docker.com/).
* [uv](https://docs.astral.sh/uv/) for Python package and environment management.

## Local Development

Run the backend locally and connect it to PostgreSQL in Docker Compose.

From the project root, start PostgreSQL and Mailpit:

```console
$ docker compose up -d db mailpit
```

Then, from `./backend/`, install the dependencies, prepare the database, and start the development server:

```console
$ uv sync
$ uv run bash scripts/prestart.sh
$ uv run fastapi dev
```

The API is available at `http://localhost:8000`, with automatic interactive docs at `http://localhost:8000/docs`.

## General Workflow

Run backend commands from `./backend/` with `uv run`. Make sure your editor uses the Python interpreter at `.venv/bin/python` in the project root.

Modify or add SQLModel models for data and SQL tables in `./backend/app/models.py`, API endpoints in `./backend/app/api/`, CRUD (Create, Read, Update, Delete) utils in `./backend/app/crud.py`.

## VS Code

There are already configurations in place to run the backend through the VS Code debugger, so that you can use breakpoints, pause and explore variables, etc.

The setup is also already configured so you can run the tests through the VS Code Python tests tab.

## Full Stack with Docker Compose

To run the backend and built frontend in Docker Compose:

```console
$ docker compose run --rm backend bash scripts/prestart.sh
$ docker compose watch
```

The application is available at `http://localhost:8000`.

### Docker Compose Override

The `compose.override.yml` file contains local settings for published ports, source synchronization, automatic image rebuilds, and backend reloads. Docker Compose applies it automatically when you run `docker compose` without an explicit file list.

To open a shell in the backend container:

```console
$ docker compose exec backend bash
```

## Backend Tests

To test the backend from the `backend` directory, run:

```console
$ uv run bash scripts/test.sh
```

The tests run with Pytest. Modify existing tests or add new ones in `./backend/tests/`. They always embed and answer with the offline fakes, whatever `MODEL_PROVIDER` says in `.env`, so they never call OpenAI or need its key.

If you use GitHub Actions, the tests will run automatically.

### Test a Running Stack

If your stack is already up and you just want to run the tests, you can use:

```bash
docker compose exec backend bash scripts/tests-start.sh
```

The `/app/backend/scripts/tests-start.sh` script calls `pytest`. If you need to pass extra arguments to `pytest`, you can pass them to that command and they will be forwarded.

For example, to stop on first error:

```bash
docker compose exec backend bash scripts/tests-start.sh -x
```

### Test Coverage

When the tests run, they generate `htmlcov/index.html`. Open it in your browser to inspect the test coverage.

## Accounts and Sessions

The only way in is an account an Administrator created. The first Administrator is created by `scripts/prestart.sh` from `FIRST_SUPERUSER` and `FIRST_SUPERUSER_PASSWORD`. There is no self-registration, no password recovery by email, and no way to delete an account. An Employee who forgets their password asks an Administrator to set a new one.

Nothing is emailed when an account is created, so the Administrator passes the initial password on themself. Emails are stored in lowercase, and letter case does not matter at sign-in.

A session lasts 8 days from sign-in and is not extended by activity; after that the Employee signs in again. To change the lifetime, set `ACCESS_TOKEN_EXPIRE_MINUTES` in the backend's environment (the default is `11520`). With Docker Compose, also add the variable to the `backend` service in `compose.yml`.

The session is a signed token kept in the browser's local storage, so it survives page reloads. Signing out removes it from that browser. The server keeps no list of sessions: a token copied elsewhere stays valid until it expires, and setting a new password does not end sessions that are already open.

## Document Indexing

Every Document's text, its Markdown or the text of its upload, is split into chunks, and each chunk is embedded as a vector and stored in the `documentchunk` table, for Conversations to retrieve from. PostgreSQL therefore needs the [pgvector](https://github.com/pgvector/pgvector) extension; the `pgvector/pgvector` image in Docker Compose has it. Publishing or editing Markdown replaces its chunks in the same change, and deleting a Document deletes them. If the embedding provider fails, the publish or edit is refused with `503` and nothing changes.

All embeddings go through `app/embeddings.py`, and all answers through `app/llm.py`. `MODEL_PROVIDER` chooses who makes them, and has no default, so the backend refuses to start until it is set:

* `openai`: OpenAI's API, with the key in `OPENAI_API_KEY`, which is a secret and stays out of Git. The models are `OPENAI_EMBEDDING_MODEL` (the default is `text-embedding-3-small`) and `OPENAI_ANSWER_MODEL` (the default is `gpt-5.4-mini`); `OPENAI_ANSWER_MAX_TOKENS` bounds one answer (the default is `4000`), `OPENAI_TIMEOUT_SECONDS` one call (the default is `30`), and `OPENAI_BASE_URL` can point at another OpenAI-compatible endpoint (EU residency, or a smoke host). Answers send `store: false` only to `api.openai.com`; other hosts that reject the field omit it. Why OpenAI: [ADR 0003](../docs/adr/0003-openai-for-embeddings-and-answers.md).
* `fake`: deterministic stand-ins that work offline and need no key, for development and tests only. They understand nothing: the fake answer quotes the passages it is given.

`EMBEDDING_DIMENSIONS` sets the size of the vectors (the default is `1536`, the most `text-embedding-3-small` makes).

Each Document records how its chunks were made: the chunking (`CHUNKING` in `app/indexing.py`, to change with the chunker) and the embedding model. To index the Documents that need it (those never indexed, and all of them after the chunking, the model or its size changes), run:

```console
$ uv run python -m app.index_documents
```

`scripts/prestart.sh` runs it on every deployment. It can be run again at any time, and exits with `1` if the provider failed on any Document, which the next run retries; in `scripts/prestart.sh` that is a warning rather than a failed deployment, since the Documents stay readable meanwhile.

## Conversations

An Employee asks a question in a Conversation, and the answer is drawn only from the Documents they can read at that moment; an Administrator's from every Document. The question is embedded like the chunks (see [Document Indexing](#document-indexing)), and the chunks most alike it are retrieved from the Documents the asker can read: who can read what is part of the retrieval query, so nothing else is ever loaded or sent to the model. Only chunks of Documents indexed with the current chunking and embedding model are compared with the question, since the others may be vectors of another size.

All answers go through `app/llm.py` (see [Document Indexing](#document-indexing) for choosing the provider). A provider sets explicit timeouts, keeps its instructions apart from the question and the Documents' text, and cites the sources it used by their index; an answer can cite only Documents that were retrieved for it. OpenAI is asked for JSON of a fixed form and not to store the request; a call that times out or meets a rate limit or a server error is tried once more after a pause. Each citation keeps the Document's id and its title at the time, so earlier answers stay as they were after a Document is retitled, deleted, or can no longer be read.

A chunk is used only if the cosine similarity of its embedding and the question's is at least `ANSWER_MIN_SIMILARITY` (from -1 to 1; the default is `0.3`), and an answer draws on at most `ANSWER_MAX_CHUNKS` chunks (the default is `8`). When no chunk is alike enough, or the model cites none of them, the answer says that none of the readable Documents answer the question and cites nothing; the model is not asked at all when nothing was retrieved. What is alike enough depends on the embedding model, so choose the threshold again whenever the model changes: run

```console
$ uv run python -m app.similarity_report "How many days of holiday do I get?" "What is the capital of France?"
```

with questions the Documents answer and questions they do not. It prints, for each question, the similarity of the five chunks most alike it, and their Documents' titles, whoever can read them, never their text. Choose a threshold below the best match of every answered question and above the best match of every one to refuse. With Docker Compose, the variables are already passed to the `backend` service in `compose.yml`.

An Employee can come back to any of their Conversations and ask a follow-up (`POST /conversations/{id}/questions`). It is retrieved for together with the earlier questions, and the model is sent the earlier questions and answers too, so a question such as "and for part-timers?" finds what it refers to. Only the latest `ANSWER_MAX_TURNS` turns are used (the default is `6`), and never a turn whose answer was given from a Document the Employee cannot read right now, a deleted one included: that answer may quote the Document. That covers every Document retrieved for the answer, kept with it, and not only those it cites, since the model may restate one it left uncited. Nor is any turn after it, which was answered with it and may restate it. Such turns still show, with its citations, when the Conversation is opened.

If a provider fails, the request answers `503` and nothing is kept. A Conversation is its owner's alone: anyone else, an Administrator included, gets `404` as if it did not exist.

## Migrations

Make sure you create a revision of your models and upgrade the database with that revision every time you change them. From the `backend` directory, use `uv` to run Alembic against the PostgreSQL container:

* Alembic is already configured to import your SQLModel models from `./backend/app/models.py`.

* After changing a model (for example, adding a column), create a revision:

```console
$ uv run alembic revision --autogenerate -m "Add column last_name to Employee model"
```

* Commit to the git repository the files generated in the alembic directory.

* After creating the revision, run the migration in the database (this is what will actually change the database):

```console
$ uv run alembic upgrade head
```

If you don't want to use migrations at all, uncomment the lines in the file at `./backend/app/core/db.py` that end in:

```python
SQLModel.metadata.create_all(engine)
```

and comment the line in the file `scripts/prestart.sh` that contains:

```console
$ alembic upgrade head
```

If you don't want to start with the default models and want to remove them / modify them, from the beginning, without having any previous revision, you can remove the revision files (`.py` Python files) under `./backend/app/alembic/versions/`. And then create a first migration as described above.

## Email Templates

The email templates are written with [React Email](https://react.email) in `./packages/react-email/`. The `emails` directory holds one component per email and the `ui` directory holds the shared components (layout, heading, callout).

The rendered HTML in `./backend/app/email-templates/` is generated from those components. It is what the application sends and should not be edited by hand.

To preview the emails while editing them, start the dev server from the root of the project:

```console
$ bun run email:dev
```

Values coming from the backend are declared as Jinja placeholders in the component props, for example `email = "{{ email }}"`. The context for each email is built in `generate_*_email()` in `./backend/app/utils.py`, so a new placeholder needs to be added there too.

Once you are done, regenerate the templates used by the application:

```console
$ bun run email:export
```
