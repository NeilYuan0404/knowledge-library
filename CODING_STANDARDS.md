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

- **Test observable behavior** through the HTTP API and E2E flows rather than internal helpers or ORM implementation details.
- **Cover negative and boundary cases:** invalid inputs, wrong credentials, unauthorized roles, disabled accounts, and empty states.

## 4. Interactive Browser Verification & Visual Acceptance

For any change that adds or modifies user-facing features, UI, or authentication flows, static code review alone is **not sufficient**:

- **Interact with the running web app.** Open the application in a real browser and manually (or via browser automation) walk through every new and affected flow—filling forms, clicking controls, reloading pages to verify persistence, testing invalid inputs/error states, and switching accounts/roles where relevant.
- **Verify console and network health.** Confirm there are no unexpected console errors, uncaught exceptions, or failed API requests during normal interaction.
- **Capture and review screenshots.** Take screenshots of every new or modified feature—covering key states (default/populated view, empty state, form/modal, validation/error feedback, and role-specific views)—and inspect them to verify layout, readability, copy accuracy, and absence of visual regressions.
- **Include evidence in the review.** Report which flows were exercised interactively, attach or reference the acceptance screenshots, and note any UI or behavioral issues discovered during hands-on testing.
