# Mortgage Case Tracker – Technical Architecture

Nov 28, 2026 · @James

## Summary

Build one well-structured application (a "modular monolith") in Python and TypeScript, hosted on Microsoft Azure in the UK, with every firm's data kept separate inside one Postgres database. That comfortably serves the first firm's 100 advisers and grows to many firms without a rewrite.

| Area | Choice |
| --- | --- |
| Backend | Python 3.12, FastAPI |
| Frontend | React with TypeScript |
| Database | PostgreSQL, one database shared by all firms, separated by row-level security |
| Hosting | Azure, UK South region |
| Logins | Email and password with two-factor for everyone; "Sign in with Microsoft" as an option for firms that want it |
| Background work | A worker container and scheduled jobs, using a Postgres-based job queue |
| Infrastructure | Terraform, deployed automatically from GitHub |
| Shape of the code | One app split into clear modules, not microservices |

The main change from the earlier build plan: the frontend moves from server-rendered pages to React. The interface we mocked up (keyboard search, live filters, an interactive stage bar) is much easier to build and maintain in React.

## Architecture

Advisers sign in with their Microsoft account and use the React app in a browser. Every request goes to one API, which checks the adviser's firm and role before touching the database.

&#91;embedded content: Architecture on Azure UK South\]

Slow work, such as importing a large CSV or sending reminder emails, is handed to a separate worker so the app stays fast. Everything inside the dashed line runs in Azure's UK South region.

## Languages and frameworks

Two languages only: Python on the server, TypeScript in the browser. Both are mainstream, so help and hiring are easy.

| Layer | Tool | Why |
| --- | --- | --- |
| API | FastAPI (Python 3.12) | Fast, typed, and generates API documentation automatically |
| Data access | SQLAlchemy 2 and Alembic | The standard Python database toolkit; Alembic versions every schema change |
| Validation | Pydantic | Checks every request and response against a defined shape |
| Job queue | Procrastinate (runs on Postgres) | Background jobs without adding another database |
| File import | Polars or pandas, openpyxl | Reads CSV and Excel exports from Finplan |
| Frontend | React, TypeScript, Vite | The most widely used way to build rich web apps |
| UI components | Tailwind CSS and shadcn/ui | Matches the dark, modern look of the mockups; components are owned, not rented |
| Tables and data | AG Grid Community (free) and TanStack Query | A spreadsheet-like grid advisers already know from Excel, for the pipeline and import preview; TanStack Query caches data from the API. Stay within free features: no row grouping, pivots or Excel export, which need the paid Enterprise licence |
| API client | Generated from the API's OpenAPI schema | Frontend and backend can't drift apart |
| Python tooling | uv, Ruff, mypy, pytest | Dependencies, linting, type checks, tests |
| Frontend tooling | pnpm, ESLint, Prettier, Vitest | The same for TypeScript |
| End-to-end tests | Playwright | Clicks through the real app in a browser before each release |

## Hosting and infrastructure

Azure in the UK South region. Mortgage firms usually run on Microsoft 365, so single sign-on is simplest there, and client data stays in the UK. Every service below is managed by Azure, so there are no servers to patch.

| Need | Azure service | Notes |
| --- | --- | --- |
| Run the API and worker | Container Apps | Runs Docker containers, scales up and down automatically |
| Scheduled jobs | Container Apps Jobs | Nightly imports, daily reminder checks |
| Host the frontend | Static Web Apps | Serves the React app from a global network |
| Database | Database for PostgreSQL, Flexible Server | Automatic backups with point-in-time restore, zone-redundant option |
| File storage | Blob Storage | Uploaded CSVs and any documents, encrypted |
| Secrets | Key Vault | Passwords and keys never live in code |
| Logins | Microsoft Entra ID | Single sign-on for firms on Microsoft 365 |
| Email | Communication Services Email | Sends chase and reminder emails from Azure |
| Monitoring | Application Insights and Azure Monitor | Logs, errors, performance and alerts in one place |
| Container images | Container Registry | Stores each built version of the app |
| Infrastructure as code | Terraform | The whole setup is rebuilt from code, identically, for each environment |

All of it is packaged in Docker, so moving to AWS's London region later would be work, but not a rewrite.

## Multiple firms and data isolation

The platform is built for many firms from day one, even though only one uses it at first. Adding this later means touching every table and query, so it is far cheaper now.

- **One database, a firm ID on every row.** Every table that holds client data carries a `firm_id`.
- **Row-level security in Postgres.** The database itself refuses to return another firm's rows, even if a bug in the code forgets to filter. Each request sets the current firm before any query runs.
- **Roles within a firm.** Adviser (own cases), manager (the whole firm and reports), firm admin (users, settings, imports). Platform staff get a separate, audited support role.
- **Settings per firm.** Stage names, reminder intervals, email templates, conversion rates and the CSV column mapping are stored per firm, not hard-coded.
- **A way out for big clients.** If a large firm later insists on its own database, the same code can point at one; nothing else changes.

This "shared database, separated rows" model is the usual choice for business software at this size: one system to run, back up and upgrade.

## Security and compliance

The app holds personal and financial data for clients of an FCA-regulated firm, so security is part of version 1, not a later phase.

| Area | What we do |
| --- | --- |
| Logins | Passwords plus two-factor for everyone, with "Sign in with Microsoft" as an option once a firm's IT provider has approved it. Sessions expire after inactivity |
| Permissions | Checked on the server for every request, by role and by firm |
| Encryption | HTTPS everywhere; database and file storage encrypted at rest |
| Secrets | Held in Key Vault; the app reaches Azure services with managed identities, not passwords |
| Audit log | Every login, view of a client, change and export recorded with who, what and when |
| Backups | Daily automatic backups with point-in-time restore; a restore tested before launch |
| Network | Database and storage not reachable from the public internet |
| Data residency | All data stored in Azure UK South |
| Retention | Agree how long closed cases are kept, then delete or anonymise automatically |
| Assurance | Cyber Essentials (Plus if possible), a penetration test before go-live, a data protection impact assessment, and a data processing agreement with each firm |
| Dependencies | Automatic security updates and vulnerability scans on every code change |

## Code structure

One application, split into modules with clear boundaries. Microservices would add cost and moving parts without benefit at this size; a well-divided monolith can have a module pulled out later if one ever needs to scale on its own.

| Module | Owns |
| --- | --- |
| identity | Users, logins, roles, firms |
| clients | Client records |
| cases | Cases, stages, stage history, notes, proc fees |
| imports | CSV and Excel upload, column mapping, preview, matching on client reference |
| integrations | Adapters for Finplan and rate sources (CSV now, APIs later) |
| reminders | Reminder rules, email templates, sending (after version 1) |
| reporting | Revenue, conversion and adjusted pipeline (after version 1) |
| audit | The audit log |

Modules talk to each other only through their public functions, never by reaching into each other's tables.

```
casetrack/
  apps/
    api/                 # FastAPI app
      app/
        modules/         # identity, clients, cases, imports, ...
          cases/
            models.py    # database tables
            schemas.py   # request and response shapes
            service.py   # business rules
            routes.py    # HTTP endpoints
        core/            # config, database, auth, firm context
        worker.py        # background job runner
      migrations/
      tests/
    web/                 # React + TypeScript
      src/
        features/        # needs-action, pipeline, case, import
        components/
        api/             # generated API client
  infra/                 # Terraform per environment
  docs/                  # PLAN.md, architecture, decisions
  .github/workflows/     # CI/CD
  docker-compose.yml     # local Postgres and services
```

## Delivery

Three environments, each built from the same infrastructure code so they behave the same way.

| Environment | Used for | Data |
| --- | --- | --- |
| Local | Day-to-day development, with Claude Code | Fake data from a seed script, Postgres in Docker |
| Staging | UAT with advisers, testing each release | Dummy or anonymised data only |
| Production | The live app | Real client data |

Code lives in GitHub, and GitHub Actions takes every change through the same path:

&#91;embedded content: Release pipeline · GitHub Actions\]

Nothing reaches production without passing the automated checks, running in staging and being approved. Database changes ship as versioned migrations, so production is never edited by hand.

## Signing in for non-technical firms

Advisers never see anything technical: they type an email and password, or click "Sign in with Microsoft". The only technical step is a one-off approval by the firm's Microsoft 365 administrator, usually an outside IT provider, before Microsoft sign-in works for that firm.

So version 1 launches with email, password and two-factor for every firm, which needs no IT involvement. Microsoft sign-in is switched on per firm once their IT provider has clicked approve, with a one-page guide we send them. Onboarding a firm never waits on their IT.

## Monitoring, logging and incidents

We find out something is wrong before advisers tell us, fix or roll back quickly, and tell affected firms plainly.

**What we record**

| Record | What it holds | Where | Kept for |
| --- | --- | --- | --- |
| Application logs | Each request and job: time, request ID, firm, user, outcome, duration. No client names, addresses or financial details | Application Insights | About 90 days |
| Errors | Full error details with the request that caused it | Application Insights (or Sentry) | About 90 days |
| Performance traces | How long each page, query and job took | Application Insights, via OpenTelemetry | About 30 days |
| Audit log | Who viewed or changed which client record, and every export | The app's own database | In line with the firm's retention policy, typically years |
| Infrastructure metrics | CPU, memory, database load, storage | Azure Monitor | About 90 days |

Keeping client details out of the application logs means logs can be read freely when fixing a problem without exposing personal data.

**How problems are spotted**

- Uptime checks hit the app every few minutes from several locations
- Alerts fire on a rise in errors, slow pages, failed imports or emails, database nearly full, or a spike in failed logins
- Alerts go to email and a Teams channel at first, and to an on-call phone tool (such as PagerDuty) once firms depend on it out of hours
- A public status page shows firms whether there is a known problem

**Severity levels**

| Level | Example | Response |
| --- | --- | --- |
| 1. Critical | App down for everyone, or a suspected data breach | Start immediately; update firms within the hour |
| 2. Major | One feature broken, such as imports or logins for one firm | Same working day |
| 3. Minor | Something awkward but usable, with a workaround | Next planned release |

Response targets are proposals to agree with the first firm and write into its contract.

**When something goes wrong**

1. **Detect:** an alert or a firm reports it.
2. **Acknowledge:** someone owns it and posts on the status page.
3. **Fix or roll back:** the previous version can be restored from the release pipeline in minutes.
4. **Communicate:** updates to affected firms until it is resolved.
5. **Review:** a short write-up of what happened, why, and what changes so it doesn't recur.

**Data breaches** follow a stricter path. As the processor of the firm's data, we must tell the firm without undue delay; the firm, as controller, has 72 hours to report a notifiable breach to the ICO. The audit log is what shows exactly whose data was affected.

**Backups and recovery**

The database is backed up automatically with point-in-time restore. We set and test targets for how much data could be lost (for example, no more than 15 minutes) and how fast service returns (for example, within 4 hours), and run a restore drill before launch and then regularly.

## Scaling path

100 advisers is a small load for this setup: the gains come from adding capacity, not changing the design. Each stage below is a response to real growth, not something to build in advance.

| Stage | Size | What changes |
| --- | --- | --- |
| 1. First firm | 1 firm, 100 advisers | Two API containers for resilience, one worker, a modest Postgres server with zone redundancy, alerts on errors and slow pages |
| 2. Early growth | Up to about 20 firms | Autoscaling API, a larger database, self-service firm onboarding, single sign-on for firms on Google or other providers, a status page and an on-call rota |
| 3. Platform | 100+ firms | A read replica or separate analytics store for heavy reports, a cache for busy pages, a dedicated database option for large firms, a recovery plan for a second region |

The things that would be hard to change later are already in from stage 1: the firm ID on every row, logins through a standard protocol (OpenID Connect), adapters for outside data, background jobs off the web server, and infrastructure as code.

## Running costs and decisions to confirm

Stage 1 hosting should be in the low hundreds of pounds a month on Azure, mostly the database. That is a rough estimate: price the exact setup in the Azure pricing calculator before quoting it. Budget separately for a one-off penetration test, Cyber Essentials certification and email sending volumes.

**Decisions to confirm**

- [ ] Azure or AWS? Azure is recommended because the firm is likely on Microsoft 365.
- [ ] Does the first firm use Microsoft 365 for logins?
- [ ] Who owns the platform and its code: a new company, the firm, or both?
- [ ] Who handles support and outages once advisers rely on it?
- [ ] How long must closed cases and client data be kept?
- [x] Infrastructure as code: Terraform (decided).
