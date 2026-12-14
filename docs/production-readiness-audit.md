# Production Readiness Audit

Procedure and report template for the eight backend dimensions in [`CODING_STANDARDS.md`](../CODING_STANDARDS.md) §5. Used by human reviewers and by the Standards axis of `/code-review` when the diff touches backend code.

This repo’s backend today is mostly **sync** FastAPI + SQLAlchemy `Session`. Apply the async / event-loop rules whenever the change introduces or edits `async def` paths or async clients; otherwise mark those bullets `[N/A]`.

## When to run

- After implementing a backend ticket, before opening a PR.
- During `/code-review` whenever `CODING_STANDARDS.md` §5 applies (any backend-touching diff).
- On request for a production-readiness pass on a module or branch.

## Execution rules

1. **Evidence only.** Every `WARN` / `BLOCKER` cites `path:line`, quotes the offending snippet, and gives a fix that fits this stack (FastAPI, SQLAlchemy, Alembic, Postgres).
2. **Skip cleanly.** If the change does not touch a dimension, mark `[N/A]`—do not invent findings.
3. **Human-check.** Dimensions 1, 2, and 5 (concurrency, migrations, authorization) require a human confirmation callout even when the agent rates them `PASS`.

## Dimensions (checklist)

### 1. Concurrency & async safety

- Shared-state mutations (roles, enablement, membership, last-Administrator, quotas) use `.with_for_update()` (with deterministic `ORDER BY` when locking multiple rows), optimistic `version` updates, or an equivalent—not unlocked select-then-update.
- `async def` bodies do not call blocking sync I/O (`time.sleep`, sync `requests`, sync file or DB drivers).

### 2. Database changes & migrations

- New columns are `nullable=True` or have a DB-level `server_default` (Python `default=` alone is not enough for zero-downtime).
- `op.drop_column` / `op.drop_table` / type-changing or renaming `op.alter_column` → **BLOCKER** unless the PR is already one step of expand → dual-write → migrate → contract.
- Large-table Postgres indexes use `postgresql_concurrently=True` with an autocommit block.

### 3. Consistency & idempotency

- Write routes (`POST` / `PUT` / `PATCH` / `DELETE`) and background jobs do not perform external network I/O inside an open DB transaction.
- Retries are safe via `UniqueConstraint` + `IntegrityError` handling or an explicit idempotency key.

### 4. External dependencies

- HTTP / LLM / Redis clients set an explicit timeout (no `timeout=None`, no library infinite defaults).
- Clients are reused (FastAPI lifespan / shared pool), not created per request.
- Retries use exponential backoff with jitter and only cover idempotent calls and transient errors (`Timeout`, 429/502/503).

### 5. Security & authorization

- Queries for resource IDs in path/body include the acting Employee / Organization scope in `.where(...)` (no IDOR).
- High-cost endpoints (LLM, mail, file generation) have rate limiting by Employee or IP when introduced.

### 6. Boundaries & query performance

- List endpoints paginate (`.limit` / `.offset` or cursor) with a Pydantic/`Query` cap on `limit`.
- No N+1: no per-row `session.execute` in loops; no lazy ORM loads that would fail under async.
- External strings/lists have `max_length` / max-item bounds.

### 7. Feature flags & config

- High-risk features and new third-party integrations are gated by a settings/env flag so production can disable them without rolling back code.

### 8. Observability & log hygiene

- No swallowed exceptions (`except Exception: pass`); failures use `logger.exception` or `exc_info=True`.
- No secrets, passwords, Authorization headers, or credential-bearing `model_dump()` in logs.
- No `logger.info` inside hot loops.

## Required report format

```markdown
### Audit summary
- **Overall risk:** [low / medium / high]
- **Blockers:** N
- **Warnings:** N
- **Human confirmation required:** (list §5 human-check dimensions that are not N/A for this diff)

### Dimension results
- **[PASS / WARN / BLOCKER / N/A] 1. Concurrency & async safety:** …
- **[PASS / WARN / BLOCKER / N/A] 2. Database changes & migrations:** …
- **[PASS / WARN / BLOCKER / N/A] 3. Consistency & idempotency:** …
- **[PASS / WARN / BLOCKER / N/A] 4. External dependencies:** …
- **[PASS / WARN / BLOCKER / N/A] 5. Security & authorization:** …
- **[PASS / WARN / BLOCKER / N/A] 6. Boundaries & query performance:** …
- **[PASS / WARN / BLOCKER / N/A] 7. Feature flags & config:** …
- **[PASS / WARN / BLOCKER / N/A] 8. Observability & log hygiene:** …
```

For each non-`PASS` / non-`N/A` item: `path:line`, violating snippet, and proposed fix. Blockers must be fixed before merge.
