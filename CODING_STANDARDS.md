# Coding & Review Standards

This document defines the coding and code-review standards for `knowledge-library`. Reviewers (human and AI) should apply these standards alongside `GLOSSARY.md`, `docs/adr/`, and automated linters/type-checkers.

## 1. Domain & Architecture Alignment

- **Use the glossary's vocabulary.** Follow `GLOSSARY.md` and `docs/agents/domain.md` in code, test names, UI copy, and documentation. Avoid terms the glossary explicitly rejects unless a ticket explicitly defers renaming.
- **Respect ADRs.** Do not contradict decisions in `docs/adr/` (e.g., single-organization boundary, administrator document oversight) without surfacing the conflict explicitly.
- **Enforce authorization server-side.** Every permission check and domain invariant must be enforced in the backend API. Never rely on UI visibility alone for access control.

## 2. Code Quality & Potential Defects

Review every diff for subtle bugs, security risks, and maintainability issues:

- **Security & authentication:**
  - Verify session/token lifecycle, sign-out cleanup (including client-side caches such as React Query), and credential handling.
  - Never leak secrets or plaintext passwords in logs, responses, or emails.
  - Auth error messages must not reveal whether an email exists.
- **Data integrity & boundaries:**
  - Normalize inputs (e.g., emails) consistently across creation, updates, and lookup—not in ad-hoc places.
  - Review database migrations carefully for safe `upgrade()`/`downgrade()` behavior and unintended data loss.
- **Clarity & simplicity:**
  - Avoid duplicated logic, dead code, leftover template features, and speculative abstractions.
  - Keep generated artifacts (such as `frontend/src/client/` and `frontend/src/routeTree.gen.ts`) regenerated and in sync with backend/route changes.

## 3. Automated Testing

- **Test behavior through the interface of the module that owns it**, not through internal helpers or ORM implementation details. Rules that a domain module owns (such as Employee administration in `backend/app/employees.py`) are tested by calling that module against Postgres; HTTP tests cover how its outcomes map to status codes, and E2E flows cover what the user sees.
- **Cover negative and boundary cases:** invalid inputs, wrong credentials, unauthorized roles, disabled accounts, and empty states.

## 4. Interactive Browser Verification & Visual Acceptance

For any change that adds or modifies user-facing features, UI, or authentication flows, static code review alone is **not sufficient**:

- **Interact with the running web app.** Open the application in a real browser and manually (or via browser automation) walk through every new and affected flow—filling forms, clicking controls, reloading pages to verify persistence, testing invalid inputs/error states, and switching accounts/roles where relevant.
- **Verify console and network health.** Confirm there are no unexpected console errors, uncaught exceptions, or failed API requests during normal interaction.
- **Capture and review screenshots.** Take screenshots of every new or modified feature—covering key states (default/populated view, empty state, form/modal, validation/error feedback, and role-specific views)—and inspect them to verify layout, readability, copy accuracy, and absence of visual regressions.
- **Include evidence in the review.** Report which flows were exercised interactively, attach or reference the acceptance screenshots, and note any UI or behavioral issues discovered during hands-on testing.

## 5. Production Readiness (human core review)

Humans do not line-read template code; they sign off on **load-bearing** diffs only. Agents and `/code-review` (Standards axis) self-scan against the dimensions below, then humans confirm the hits.

**How to use**

1. After implementation, self-scan this list. Output only **hit** dimensions: `file:line` + the snippet. Mark untouched dimensions `[N/A]`—do not pad.
2. Humans review those snippets and decide; ordinary CRUD and styling may be skipped.
3. **Default human-required:** auth, payments (if present), permission-in-retrieval, corpus/vector changes, migration scripts. Agents must flag these even when they look correct.

Full procedure and report template: [`docs/production-readiness-audit.md`](docs/production-readiness-audit.md). Report each dimension as `PASS` / `WARN` / `BLOCKER` / `N/A` with `file:line` evidence.

### P0 · Backend & data

1. **Concurrency & resource races** _(human-check when shared state is mutated)_
   Shared-state updates (roles, enablement, membership, quotas, last-of-kind invariants) must not be “select → decide in memory → update” without a lock. Use pessimistic locking (`.with_for_update()` with deterministic `ORDER BY`), optimistic versioning (`WHERE version = …`), or a distributed lock. In `async def` paths, do not call blocking sync I/O (`time.sleep`, sync `requests`, sync file/DB drivers).

2. **Schema & zero-downtime migrations** _(human-check)_
   New columns must be `nullable=True` or have a DB-level `server_default` (Python defaults alone fail rolling deploys). Never `DROP` / `RENAME` an in-use column in one release—use expand → dual-write → backfill → switch reads → drop old. Large-table Postgres indexes use `postgresql_concurrently=True` in an autocommit block.

3. **Consistency & idempotency**
   Write routes, webhooks, and queue consumers must not leave half-applied state on retry. Prefer a UniqueConstraint / `IntegrityError` path or an `Idempotency-Key` (DB / Redis). **Do not call external networks inside an open DB transaction** (LLM, SMS, payment, etc.).

4. **External dependencies & cascading failure**
   Every HTTP/LLM/Redis client sets explicit connect/read timeouts (no infinite defaults). Reuse a lifespan-scoped shared client / pool; do not create-and-destroy a client per request. Retries use exponential backoff with jitter and cover only idempotent calls / transient failures (`Timeout`, 429/502/503).

5. **Security & authorization boundaries** _(human-check)_
   Resource IDs in path/body must be scoped in the query (`WHERE` includes the acting Employee / Organization). High-cost endpoints (LLM, export, SMS) need rate limiting by Employee or IP when introduced. JWT: explicit `algorithms`; short-lived access tokens with a clear refresh story; know that signed tokens cannot be revoked unilaterally before expiry without separate storage.

### P0 · RAG / knowledge library

These are P0 for this product. If the diff does not touch retrieval, prompts, LLM calls, or corpus/vector pipelines, mark them `[N/A]`. When it does, the touched R-dimensions are **human-check**.

R1. **Permission in retrieval** _(human-check when retrieval is touched)_
   ACL / tenant filters must be forced in or before the retrieval query—not hoped for after generation. Tests must cover: user A must not retrieve user B’s documents.

R2. **Answer checkability & eval bar**
   Citations must resolve to a concrete chunk / source location. No-hit behavior is explicit (refuse or generic-only—never pretend grounded). Retrieval-strategy changes need a minimal golden-set regression in CI or they are not mergeable.

R3. **Prompt / tool injection & exfiltration** _(human-check when prompts or tools are touched)_
   System instructions stay isolated from untrusted user/document content; tool/system roles must not be overridable by that content. Retrieval and context inclusion of high-sensitivity corpora need human confirmation.

R4. **LLM cost, streaming & degradation**
   Per-request / per-user token or cost caps; streaming must be cancellable; on timeout, degrade to retrieval-only or disable generation. Review together with dimensions 4 and 7 (timeouts, pools, stream cleanup).

R5. **Corpus & vector asset changes** _(human-check)_
   Document delete/update and vector delete/update are atomic or reconcilable. Changing embedding model or chunking is a vector-side migration: version isolation or a full rebuild plan—no silent mixed-space retrieval.

### P1 · Resilience & operations

6. **Boundaries & large data**
   List queries paginate with a hard `limit` cap. Kill N+1 (`selectinload` / `joinedload`). External strings/lists carry `max_length` / max-item bounds.

7. **Resource leaks & background work**
   Uploads, exports, SSE, and `BackgroundTasks` / queue dispatch release handles via `with` / `async with` / `finally`, including error paths. In-memory queues have `maxsize`.

8. **Release control & config drift**
   High-risk new capabilities (new model, new retrieval, new permission model) ship behind a Feature Flag for instant degrade. `.env` is not committed; production config is reconcilable against code defaults; secret rotation path is clear.

9. **Observability & compliant logs**
   No swallowed exceptions (`except Exception: pass`); core paths use `logger.exception` (or equivalent) and feed alerts. Never log full bodies, passwords, tokens, keys, or PII. Prefer tracing fields that record which documents/chunks a retrieval hit (for incidents and eval feedback).

### P1 · Frontend baseline (when there is a Web diff)

10. **Frontend three**
    - **Blank screen:** optional chaining + defaults; top-level `ErrorBoundary`.
    - **Secrets:** zero secrets / test tokens in frontend code.
    - **Self-DDoS:** `useEffect` dependencies must not loop-hammer the backend.

    Weight is below P0 and R1–R5 while the main line is backend + RAG.
