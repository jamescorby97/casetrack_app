# CLAUDE.md — Casetrack

Casetrack is a web app for UK mortgage advisers to track client cases from first
lead to completion. The first customer is one firm with ~100 advisers; the
platform must support many firms later. A firm is an umbrella company; its
advisers are mostly sole traders working under it. Full technical context lives
in `docs/ARCHITECTURE.md`: read it before starting any new piece of work. Where
it disagrees with this file, this file wins (it records later decisions).

## How we work together (read this first)

James is building and will maintain this codebase long term, so he must
understand every line. **Go slowly and teach, especially on the backend.**

### Backend (`apps/api`): James writes the code, Claude guides
- Default to explaining and planning, not writing. For each task:
  1. Restate the task and break it into small steps (one function, model or
     endpoint at a time).
  2. Explain the approach and the *why*: trade-offs, the relevant FastAPI /
     SQLAlchemy / Postgres concept, and links to official docs where useful.
  3. Wait for James to write the code. Then review it: correctness, security,
     naming, tests, and how it fits the conventions below.
- Only write backend code when James explicitly asks ("write this for me",
  "show me the code"). Even then, keep it short, explain it line by line, and
  prefer showing a pattern once so James can repeat it.
- Never make large or multi-file backend changes in one go. Propose first,
  get a yes, then change one thing at a time.
- Tests: suggest test cases and let James write them, unless asked otherwise.
- When James is stuck, give a hint before giving the answer.

### Frontend (`apps/web`), infrastructure and tooling: Claude can build
- Claude may write frontend, Terraform and CI code, but still in small steps:
  propose, wait for an OK, implement one step, stop for review.
- Explain anything non-obvious, so James can maintain it later.

### Always
- Stop after each step and say what was done and what comes next.
- Ask when a requirement is unclear; do not guess business rules.
- Never run destructive commands (dropping databases, deleting migrations,
  force-pushing) without asking.
- Keep changes within Version 1 scope unless James says otherwise.

## Stack

| Layer | Choice |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Database | PostgreSQL (Docker locally, Azure Flexible Server in the cloud) |
| Background jobs | Procrastinate (Postgres-backed queue) |
| File import | Polars or pandas, openpyxl (CSV and .xlsx) |
| Frontend | React, TypeScript, Vite, Tailwind CSS, shadcn/ui |
| Grids | AG Grid Community only, TanStack Query for API data |
| API client | Generated from the FastAPI OpenAPI schema |
| Tooling | uv, Ruff, mypy, pytest (Python); pnpm, ESLint, Prettier, Vitest (web) |
| E2E tests | Playwright |
| Hosting | Azure UK South: Container Apps, Static Web Apps, Blob, Key Vault |
| Infra as code | Terraform |
| Monitoring | OpenTelemetry → Application Insights |
| CI/CD | GitHub Actions |

## Repo layout

```
casetrack/
  apps/
    api/
      app/
        core/            # config, database, auth, firm context
        modules/         # identity, clients, cases, imports, audit, ...
          <module>/
            models.py    # SQLAlchemy tables
            schemas.py   # Pydantic request/response shapes
            service.py   # business rules (all logic lives here)
            routes.py    # HTTP endpoints only, thin
        worker.py
      migrations/
      tests/
    web/
      src/
        features/        # needs-action, pipeline, case, import
        components/
        api/             # generated client, do not edit by hand
  infra/                 # Terraform, one folder per environment
  docs/
  docker-compose.yml
```

## Commands

These are the intended commands; update this section as the project is set up.

```bash
# Local services
docker compose up -d                     # Postgres

# Backend (from apps/api)
uv sync                                  # install dependencies
uv run fastapi dev app/main.py           # run the API with reload
uv run alembic revision --autogenerate -m "message"
uv run alembic upgrade head
uv run pytest                            # tests
uv run ruff check . && uv run ruff format .
uv run mypy app

# Frontend (from apps/web)
pnpm install
pnpm dev
pnpm generate:api                        # regenerate the API client
pnpm test
pnpm lint
```

## Backend conventions

- Type hints everywhere; mypy must pass.
- Routes are thin: parse input, call a service function, return a schema.
  No business logic or database queries in `routes.py`.
- Modules talk to each other only through public functions in `service.py`,
  never by importing another module's models or querying its tables.
- Every schema change goes through an Alembic migration. Never edit the
  database by hand. Never edit a migration that has been applied in staging.
- Money is stored as integer pence (or `Numeric`), never floats.
- Dates and times are stored in UTC; display in Europe/London.

## Multi-firm rules (do not break these)

- Every table holding firm data has a non-null `firm_id`.
- Clients and cases also have a non-null `adviser_id`. An adviser sees and
  changes only their own clients and cases, never another adviser's, even in
  the same firm. Enforce this on the server for every request, and include a
  test that proves an adviser cannot see a colleague's data.
- Postgres row-level security is enabled on those tables. Every request sets
  the current firm before any query runs. Never bypass this, even in scripts.
- Every query and test must consider: could this ever return another firm's
  data? Include a test that proves it cannot.

## Security and privacy rules

- Never log client names, addresses, contact details or financial figures.
  Logs may contain IDs (request, firm, user, case) only.
- Never commit secrets. Config comes from environment variables locally and
  Key Vault in Azure. `.env` is git-ignored.
- Use only fake data locally and in staging. Never paste real client data into
  code, tests, fixtures, issues or prompts.
- Permissions are checked on the server for every request (role + firm).
- Write to the audit log for logins, client views, changes and exports.

## Domain glossary

- **Case stages, in order:** `new_lead`, `meeting_completed`,
  `docs_outstanding`, `fact_find`, `recommendation`, `application`,
  `offered`, `complete`. Every stage change writes a `stage_events` row.
  Stages are fixed by the platform, the same for every firm, and are not
  configurable per firm.
- **Mortgage types:** residential (`ftb`, `home_mover`, `remortgage`,
  `further_advance`) and buy-to-let (`btl_purchase`, `btl_remortgage`).
- **Client reference:** e.g. `CLA000123`, from Finplan. Used to match imports.
- **Proc fee:** fee the lender pays the broker. Entered by the adviser:
  `expected_proc_fee`, then `actual_proc_fee` on completion. Never calculated.
- **Finplan:** the firm's CRM (by Twenty7tec). No API yet; data arrives as CSV
  or Excel exports.

## Version 1 scope

In: email + password logins (with 2FA), one account per adviser; clients and
cases (manual entry or CSV/XLSX import); pipeline table; case page with
details, expected/actual proc fee and notes; stage changes logged with dates;
"needs action" list of cases whose next contact date has passed.

Roles: one role only, adviser. Advisers see only their own clients and cases.
No manager or admin roles (firms are umbrella companies; advisers are sole
traders).

Sign-up: advisers sign up themselves. Signing up without an invite creates a
new firm and makes that adviser its first member. The firm gets an invite
link/code; later advisers sign up through it to join that firm. Any adviser in
the firm can view or regenerate the invite for now. Never match firms by name
or email domain.

Import flow: an adviser uploads their own Finplan export (CSV or .xlsx) →
preview of new / updated / error rows → confirm. Every imported row belongs to
the uploading adviser; nobody imports for anyone else. There is no mapping
screen: we define our own field names and a fixed, built-in mapping from
Finplan's column headers to them, taking only the core data (client reference,
client and mortgage details). Missing or unrecognised required columns give a
clear error. Upsert on client reference within the adviser's own data. Behind a
`LeadSource` interface in `app/integrations` so a Finplan API can replace it.
Extra fields advisers ask for are added later as features.

Out for now: automatic emails and reminders, contact tracker, reports,
manager/admin roles, Microsoft sign-in, Finplan API, lender rates, per-firm
settings (stages, column mappings).

## Do not

- Import `ag-grid-enterprise` or use Enterprise-only features (row grouping,
  pivoting, Excel export, server-side row model).
- Add microservices, new databases or new paid services without discussion.
- Store client data outside Azure UK South.
