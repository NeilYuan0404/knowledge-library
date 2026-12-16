# Production Readiness Audit

Procedure and report template for the human core-review dimensions in [`CODING_STANDARDS.md`](../CODING_STANDARDS.md) §5. Used by human reviewers and by the Standards axis of `/code-review` when the diff touches backend, RAG, or (for dimension 10) frontend code.

Humans do not line-read template code; they sign off on **load-bearing** diffs. Agents self-scan first and surface only hits.

This repo’s backend today is mostly **sync** FastAPI + SQLAlchemy `Session`. Apply async / event-loop rules whenever the change introduces or edits `async def` paths or async clients; otherwise mark those bullets `[N/A]`. RAG dimensions (R1–R5) are `[N/A]` until the diff touches retrieval, prompts, LLM calls, or corpus/vector pipelines.

## When to run

- After implementing a backend or RAG ticket, before opening a PR.
- During `/code-review` whenever `CODING_STANDARDS.md` §5 applies.
- On request for a production-readiness pass on a module or branch.

## Execution rules

1. **Hits only.** Self-scan every dimension. Output only dimensions the diff **hits**: `path:line`, the offending or load-bearing snippet, and (for `WARN` / `BLOCKER`) a fix that fits this stack (FastAPI, SQLAlchemy, Alembic, Postgres). Untouched dimensions are `[N/A]`—do not invent findings or pad.
2. **Humans review snippets.** Ordinary CRUD and styling may be skipped. Humans decide on the surfaced hits.
3. **Default human-required.** Even when rated `PASS`, agents must list for human confirmation any non-`N/A` among: auth (dimension 5), payments (if present), permission-in-retrieval (R1), corpus/vector changes (R5), migration scripts (dimension 2). Also flag dimension 1 when shared state is mutated, and any other touched R-dimension (R2–R4) when prompts, tools, streaming, or retrieval strategy change.

## Dimensions (checklist)

### P0 · Backend & data

#### 1. Concurrency & resource races

- Shared-state mutations (roles, enablement, membership, last-Administrator, quotas) use `.with_for_update()` (with deterministic `ORDER BY` when locking multiple rows), optimistic `version` updates, or an equivalent—not unlocked select-then-update.
- `async def` bodies do not call blocking sync I/O (`time.sleep`, sync `requests`, sync file or DB drivers).

#### 2. Schema & zero-downtime migrations

- New columns are `nullable=True` or have a DB-level `server_default` (Python `default=` alone is not enough for rolling deploys).
- `op.drop_column` / `op.drop_table` / type-changing or renaming `op.alter_column` → **BLOCKER** unless the PR is already one step of expand → dual-write → backfill → switch reads → drop old.
- Large-table Postgres indexes use `postgresql_concurrently=True` with an autocommit block.

#### 3. Consistency & idempotency

- Write routes (`POST` / `PUT` / `PATCH` / `DELETE`), webhooks, and queue consumers do not perform external network I/O inside an open DB transaction (LLM, SMS, payment, etc.).
- Retries are safe via `UniqueConstraint` + `IntegrityError` handling or an explicit `Idempotency-Key` (DB / Redis).

#### 4. External dependencies & cascading failure

- HTTP / LLM / Redis clients set explicit connect and read timeouts (no `timeout=None`, no library infinite defaults).
- Clients are reused (FastAPI lifespan / shared pool), not created per request.
- Retries use exponential backoff with jitter and only cover idempotent calls and transient errors (`Timeout`, 429/502/503).

#### 5. Security & authorization boundaries

- Queries for resource IDs in path/body include the acting Employee / Organization scope in `.where(...)` (no IDOR).
- High-cost endpoints (LLM, export, SMS, file generation) have rate limiting by Employee or IP when introduced.
- JWT uses an explicit `algorithms` list; access tokens are short-lived with a clear refresh story; reviewers know signed tokens cannot be unilaterally revoked before expiry without separate storage.

### P0 · RAG / knowledge library

#### R1. Permission in retrieval

- ACL / tenant filters are forced in or before the retrieval query—not applied only after generation or via prompt instructions.
- Tests cover: user A must not retrieve user B’s documents.

#### R2. Answer checkability & eval bar

- Citations resolve to a concrete chunk / source location.
- No-hit behavior is explicit (refuse or generic-only—never pretend grounded).
- Retrieval-strategy changes ship with a minimal golden-set regression in CI; without it, not mergeable.

#### R3. Prompt / tool injection & exfiltration

- System instructions are isolated from untrusted user/document content; tool/system roles cannot be overridden by that content.
- Retrieval and context inclusion of high-sensitivity corpora are called out for human confirmation.

#### R4. LLM cost, streaming & degradation

- Per-request / per-user token or cost caps exist when LLM calls are introduced.
- Streaming is cancellable; on timeout, degrade to retrieval-only or disable generation.
- Review together with dimensions 4 and 7 (timeouts, connection pools, stream cleanup on error paths).

#### R5. Corpus & vector asset changes

- Document delete/update and vector delete/update are atomic or reconcilable (no orphan vectors / half-reingests left unexplained).
- Embedding-model or chunking changes are treated as a vector-side migration: version isolation or a documented full rebuild—no silent mixed-space retrieval.

### P1 · Resilience & operations

#### 6. Boundaries & large data

- List endpoints paginate (`.limit` / `.offset` or cursor) with a Pydantic/`Query` hard cap on `limit`.
- No N+1: no per-row `session.execute` in loops; prefer `selectinload` / `joinedload`; no lazy ORM loads that would fail under async.
- External strings/lists have `max_length` / max-item bounds.

#### 7. Resource leaks & background work

- Uploads, exports, SSE, and `BackgroundTasks` / queue dispatch release resources via `with` / `async with` / `finally`, including exception paths.
- In-memory queues have `maxsize`.

#### 8. Release control & config drift

- High-risk new capabilities (new model, new retrieval, new permission model) and new third-party integrations are gated by a Feature Flag / settings env so production can degrade without a code rollback.
- `.env` is not committed; production config is reconcilable against code defaults; secret rotation path is clear.

#### 9. Observability & compliant logs

- No swallowed exceptions (`except Exception: pass`); core-path failures use `logger.exception` or `exc_info=True` and feed alerts.
- No full request/response bodies, passwords, tokens, keys, or PII in logs; no credential-bearing `model_dump()`; no `logger.info` inside hot loops.
- Prefer retrieval trace fields that record which documents/chunks were hit (for incidents and eval feedback).

### P1 · Frontend baseline

#### 10. Frontend three

- **Blank screen:** optional chaining + defaults; top-level `ErrorBoundary` where the app shell warrants it.
- **Secrets:** zero secrets / test tokens in frontend bundles or source.
- **Self-DDoS:** `useEffect` (and similar) dependencies must not loop-hammer the backend.

Weight is below P0 and R1–R5 while the main line is backend + RAG. Mark `[N/A]` when the diff has no Web UI change.

## Required report format

```markdown
### Audit summary
- **Overall risk:** [low / medium / high]
- **Blockers:** N
- **Warnings:** N
- **Human confirmation required:** (default human-required dimensions that are not N/A for this diff, plus dimension 1 when shared state is mutated, plus any other touched R-dimensions)

### Dimension results
- **[PASS / WARN / BLOCKER / N/A] 1. Concurrency & resource races:** …
- **[PASS / WARN / BLOCKER / N/A] 2. Schema & zero-downtime migrations:** …
- **[PASS / WARN / BLOCKER / N/A] 3. Consistency & idempotency:** …
- **[PASS / WARN / BLOCKER / N/A] 4. External dependencies & cascading failure:** …
- **[PASS / WARN / BLOCKER / N/A] 5. Security & authorization boundaries:** …
- **[PASS / WARN / BLOCKER / N/A] R1. Permission in retrieval:** …
- **[PASS / WARN / BLOCKER / N/A] R2. Answer checkability & eval bar:** …
- **[PASS / WARN / BLOCKER / N/A] R3. Prompt / tool injection & exfiltration:** …
- **[PASS / WARN / BLOCKER / N/A] R4. LLM cost, streaming & degradation:** …
- **[PASS / WARN / BLOCKER / N/A] R5. Corpus & vector asset changes:** …
- **[PASS / WARN / BLOCKER / N/A] 6. Boundaries & large data:** …
- **[PASS / WARN / BLOCKER / N/A] 7. Resource leaks & background work:** …
- **[PASS / WARN / BLOCKER / N/A] 8. Release control & config drift:** …
- **[PASS / WARN / BLOCKER / N/A] 9. Observability & compliant logs:** …
- **[PASS / WARN / BLOCKER / N/A] 10. Frontend three:** …
```

For each non-`PASS` / non-`N/A` item: `path:line`, snippet, and proposed fix. Blockers must be fixed before merge. For human-required hits rated `PASS`, still quote the load-bearing snippet so a human can sign off without hunting the diff.
