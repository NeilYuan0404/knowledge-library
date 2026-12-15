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

## 5. Production Readiness (backend)

For every backend-touching diff, `/code-review` (Standards axis) and human reviewers apply the eight dimensions below. Mark a dimension `[N/A]` when the change does not touch that concern—do not pad. Dimensions that change shared state, migrations, or authorization are **human-check** items: agents must flag them for human confirmation even when they look correct.

Full audit procedure and report template: [`docs/production-readiness-audit.md`](docs/production-readiness-audit.md). Load that doc when running a Standards review that includes this section, and report each dimension as `PASS` / `WARN` / `BLOCKER` / `N/A` with `file:line` evidence.

1. **Concurrency & async safety** _(human-check when shared state is mutated)_
   Shared-state updates (roles, enablement, membership, quotas, last-of-kind invariants) must not be “select → decide in Python → update” without a lock. Use SQLAlchemy pessimistic locking (`.with_for_update()` with deterministic `ORDER BY`), optimistic versioning, or an equivalent. In `async def` paths, do not call blocking sync I/O (`time.sleep`, sync `requests`, sync file/DB drivers).

2. **Database changes & migrations** _(human-check)_
   New columns must be `nullable=True` or have a DB-level `server_default` for zero-downtime. `op.drop_*`, type-changing `op.alter_column`, and renames are **BLOCKER**s unless split into expand → dual-write → migrate → contract. PostgreSQL indexes on large tables use `postgresql_concurrently=True` inside an autocommit block.

3. **Consistency & idempotency**
   Write routes and jobs must not leave half-applied state. Do not perform external network I/O inside an open DB transaction. Idempotency for retries uses a UniqueConstraint / `IntegrityError` path or an explicit idempotency key—not “hope the client only sends once.”

4. **External dependencies**
   Every HTTP/LLM/Redis client call sets an explicit timeout. Prefer a lifespan-scoped shared client over `async with httpx.AsyncClient()` per request. Retries use exponential backoff with jitter and only cover idempotent calls / transient failures (`Timeout`, 429/502/503).

5. **Security & authorization** _(human-check)_
   Resource-ID path/body params must be scoped in the query (`WHERE` includes the acting Employee / Organization boundary). High-cost endpoints (LLM, mail, file generation) need rate limiting by Employee or IP when introduced.

6. **Boundaries & query performance**
   List queries are paginated (`.limit` / `.offset` or cursor), with `limit` capped via Query/Pydantic. Avoid N+1 and unscoped `.all()`. External string/list inputs carry `max_length` / max-item bounds.

7. **Feature flags & config**
   High-risk new features or new third-party integrations ship behind a settings/env flag so production can disable them without a code rollback.

8. **Observability & log hygiene**
   Do not swallow exceptions (`except Exception: pass`). Log failures with stack traces (`logger.exception` / `exc_info=True`). Never log secrets, passwords, full Authorization headers, or whole `model_dump()` of credential-bearing models. No `logger.info` inside hot loops.
