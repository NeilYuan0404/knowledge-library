# Full Stack FastAPI Template

[![Test Docker Compose](../../actions/workflows/test-docker-compose.yml/badge.svg)](../../actions/workflows/test-docker-compose.yml)
[![Test Backend](../../actions/workflows/test-backend.yml/badge.svg)](../../actions/workflows/test-backend.yml)

## Technology Stack and Features

- ⚡ [**FastAPI**](https://fastapi.tiangolo.com) for the Python backend API.
  - 🧰 [SQLModel](https://sqlmodel.tiangolo.com) for the Python SQL database interactions (ORM).
  - 🔍 [Pydantic](https://docs.pydantic.dev), used by FastAPI, for the data validation and settings management.
  - 💾 [PostgreSQL](https://www.postgresql.org) as the SQL database.
- 🚀 [React](https://react.dev) for the frontend.
  - 🧩 Built into the backend application and served by FastAPI on the same domain as the API.
  - 💃 Using TypeScript, hooks, [Vite](https://vitejs.dev), and other parts of a modern frontend stack.
  - 🎨 [Tailwind CSS](https://tailwindcss.com) and [shadcn/ui](https://ui.shadcn.com) for the frontend components.
  - 🤖 An automatically generated frontend client.
  - 🧪 [Playwright](https://playwright.dev) for end-to-end testing.
  - 🦇 Dark mode support.
- ☁️ [FastAPI Cloud](https://fastapicloud.com) for deployment.
- 🐋 [Docker Compose](https://www.docker.com) for local services and self-hosted deployment.
  - 📞 [Traefik](https://traefik.io) as a reverse proxy with automatic HTTPS.
- 🔒 Secure password hashing by default.
- 🔑 JWT (JSON Web Token) authentication.
- 👤 Accounts created only by an Administrator, with no self-registration.
- ✉️ [React Email](https://react.email) for email templates.
- 📬 [Mailpit](https://mailpit.axllent.org) for local email testing during development.
- ✅ Tests with [Pytest](https://pytest.org).
- 🏭 CI (continuous integration) and CD (continuous deployment) based on GitHub Actions.

### Dashboard Login

![Dashboard login screenshot](img/login.png)

### Dashboard - Administrator

![Administrator dashboard screenshot](img/dashboard.png)

### Dashboard - Dark Mode

![Dark mode dashboard screenshot](img/dashboard-dark.png)

### Mailpit - Local Email Testing

![Mailpit screenshot](img/mailpit.png)

### Interactive API Documentation

![API docs](img/docs.png)

## How to Use It

Click the **Use this template** button at the top of this page to create a new repository.

## Backend Development

Backend docs: [backend/README.md](./backend/README.md).

## Frontend Development

Frontend docs: [frontend/README.md](./frontend/README.md).

## Deployment

FastAPI Cloud deployment: [deployment.md](./deployment.md).

Self-hosted deployment with Docker Compose: [deployment-docker-compose.md](./deployment-docker-compose.md).

## Development

General development docs: [development.md](./development.md).

This includes the local FastAPI and Vite workflow, Docker Compose services, `.env` configuration, and more.

## Post-MVP: Permission-aware RAG (spec)

> MVP = current FastAPI template (JWT + `employee` CRUD).  
> This section is the **acceptance sketch for RAG after MVP**: document ACL at retrieval time (filter-before-rank), not prompt-time secrecy.

### Hard rules

1. **Filter before rank** — ACL is a `WHERE` predicate on the same query that ranks chunks; never top-k then drop.
2. **Fail closed** — ACL parse failure → `allowed_*` empty + `acl_status = 'unparseable'`; nobody can retrieve it until fixed.
3. **Store groups, not expanded users** — document ACL holds `group:finance`, not hundreds of employee ids; membership changes only touch `group_members`.

### Logical schema (four tables + inherited chunks)

Maps onto this repo: MVP table `employee` plays the role of `users` below. Chunks inherit document ACL (no per-chunk ACL in the resume slice).

```text
users / employee          -- already in MVP
  id uuid PK
  email text UNIQUE
  hashed_password text
  is_active bool

groups
  id uuid PK
  name text UNIQUE          -- e.g. finance, eng

group_members
  group_id uuid FK → groups.id
  employee_id uuid FK → employee.id
  PRIMARY KEY (group_id, employee_id)

documents
  id uuid PK
  title text
  owner_employee_id uuid FK → employee.id
  acl_status text           -- 'ok' | 'unparseable' | 'revoked'
  acl_version int           -- bump when ACL changes
  allowed_employee_ids uuid[]   -- optional direct grants
  allowed_group_ids uuid[]      -- preferred: grant by group

-- chunks (RAG body; ACL inherited from documents)
chunks
  id uuid PK
  document_id uuid FK → documents.id
  ord int
  content text
  -- embedding vector added when vector search lands (pgvector)
```

Ingest write rules:

| Outcome | `allowed_*` | `acl_status` |
|---------|-------------|--------------|
| ACL parsed OK | written | `ok` |
| ACL unreadable | emptied | `unparseable` |
| Delete / revoke | n/a | `revoked` (or hard-delete doc + chunks together) |

### Demo seed (README acceptance story)

| Actor | Group | Document | Expectation |
|-------|-------|----------|-------------|
| alice | finance | 薪资政策（仅 `finance`） | Ask → hits + citations |
| bob | eng | — | Same ask → **0 hits** / refuse |
| (any) | — | doc with `acl_status=unparseable` | **Never** in retrieval results |

### Three queries that the retrieval layer must satisfy

Principals are always taken from the **verified JWT** (`employee_id` → `group_members`), never from the client body.

```sql
-- Shared: resolve caller's group ids
-- :employee_id comes from JWT after auth

-- ① alice 的可读文档（列表 / 检索前过滤面）
SELECT d.id, d.title
FROM documents d
WHERE d.acl_status = 'ok'
  AND (
        :employee_id = ANY (d.allowed_employee_ids)
     OR d.allowed_group_ids && (
          SELECT COALESCE(array_agg(gm.group_id), '{}')
          FROM group_members gm
          WHERE gm.employee_id = :employee_id
        )
     OR d.owner_employee_id = :employee_id   -- optional: owners always read
  );
-- Seed: :employee_id = alice → includes 「薪资政策」
```

```sql
-- ② bob 问「薪资政策」→ 必须为空（无权与不存在同形）
SELECT c.id, c.content, d.title
FROM chunks c
JOIN documents d ON d.id = c.document_id
WHERE d.acl_status = 'ok'
  AND d.title ILIKE '%薪资政策%'
  AND (
        :employee_id = ANY (d.allowed_employee_ids)
     OR d.allowed_group_ids && (
          SELECT COALESCE(array_agg(gm.group_id), '{}')
          FROM group_members gm
          WHERE gm.employee_id = :employee_id
        )
  )
ORDER BY /* vector / keyword rank here — only over the filtered set */
LIMIT :k;
-- Seed: :employee_id = bob → 0 rows (eng ∩ finance = ∅)
```

```sql
-- ③ unparseable 文档永不出现在结果（不变式 / 负向验收）
-- Every retrieval path MUST include acl_status = 'ok'.
-- Negative check after any ask:

SELECT count(*) AS leak_count
FROM chunks c
JOIN documents d ON d.id = c.document_id
WHERE d.acl_status <> 'ok'   -- includes 'unparseable' and 'revoked'
  AND c.id = ANY (:returned_chunk_ids);
-- Expect: leak_count = 0 for alice, bob, and every other caller
```

When vector search is added, the same `acl_status = 'ok'` + principals predicate stays **inside** the ANN / hybrid SQL (or engine filter), so Top-K is Top-K *of readable chunks only*.

### Explicitly deferred (still post-MVP, not this sketch)

- Real IdP / SharePoint ACL sync  
- Section-level (paragraph) ACL  
- Embedding versioning / rechunk migration details  
- Golden-set harness wiring (but the three queries above are the first ACL fixtures)

## Release Notes

Check the file [release-notes.md](./release-notes.md).

## License

The Full Stack FastAPI Template is licensed under the terms of the MIT license.
