# MediFlow: System Architecture

Read this before writing code. Requirements: SRS v5.0 and `requirements.md`. Boundaries for AI: `rules.md`.

## 1. Shape

One **modular monolith**: one backend codebase, one database, strict module boundaries. No microservices, Kafka or Kubernetes.

```
Browser
  |  HTTPS
Reverse proxy (Caddy) --- /        -> web   (Next.js)
                      \-- /api/v1  -> api   (FastAPI)
                                       |-- MySQL 8.4   (all business data)
                                       |-- Redis       (queue broker, rate limits)
                                       |-- S3 storage  (private files)
worker (Celery)    same code as api; also file scan -> ClamAV
scheduler (Celery beat, exactly one instance)
```

Web and API share one origin, so session cookies work without CORS.

## 2. Technology stack

| Layer | Choice | Notes |
|---|---|---|
| Web | Next.js 16 (App Router), React, TypeScript strict | 16.5.3 or newer patch; 16.5.2 carried security fixes |
| Node | Node.js 26 LTS, pnpm | |
| Styling | Tailwind CSS v4, shadcn/ui (Radix) | Accessible components, owned in our repo |
| Forms and data | React Hook Form, Zod, TanStack Query | |
| API types | `openapi-typescript` | Generated from the backend; never hand-written |
| API | Python 3.14, FastAPI, Pydantic 2 | |
| Data access | SQLAlchemy 2 (**synchronous** sessions), Alembic, PyMySQL | One simple model shared with Celery |
| Database | MySQL 8.4 LTS, InnoDB, utf8mb4 | |
| Jobs | Celery, Celery beat, Redis | |
| Files | S3 API via boto3; **SeaweedFS** locally | Do not use MinIO: its community repository is archived |
| Scanning | ClamAV container | |
| Security libs | argon2-cffi, pyotp, cryptography, python-magic | |
| Documents | WeasyPrint (PDF), openpyxl (XLSX), python-barcode | |
| Python tooling | uv, Ruff, mypy, pytest | |
| Web tooling | ESLint, Prettier, Vitest, Testing Library, Playwright | |
| Load test | k6 | |
| Delivery | Docker, Docker Compose, GitHub Actions | |

Items beyond the SRS stack are engineering choices. **Pin exact versions** in phase P0.1 and commit both lock files.

## 3. Folder structure

```
mediflow/
├── PRD.md  requirements.md  architecture.md  design.md  phases.md  rules.md
├── memory.md                  # created when coding starts
├── AGENTS.md                  # one line: "Read rules.md, then memory.md"
├── .env.example               # names only, no real values
├── .gitignore
├── docker-compose.yml
├── reference-design/          # Stitch output: look only, deleted before deployment
├── .github/workflows/ci.yml
├── infra/                     # Dockerfiles, Caddyfile, backup and restore scripts
├── apps/
│   ├── api/
│   │   ├── pyproject.toml  uv.lock  alembic.ini
│   │   ├── migrations/
│   │   ├── src/mediflow/
│   │   │   ├── main.py        # app factory, middleware, routers
│   │   │   ├── worker.py      # Celery app and schedules
│   │   │   ├── core/          # config, db, security, errors, authz, pagination,
│   │   │   │                  # idempotency, outbox, state_machine, money, clock
│   │   │   ├── modules/
│   │   │   │   ├── identity/  organization/  patient/  scheduling/  billing/
│   │   │   │   ├── clinical/  prescriptions/  laboratory/  inventory/
│   │   │   │   └── notifications/  reporting/  audit/  files/
│   │   │   └── workflows/     # actions spanning modules, e.g. book_appointment.py
│   │   └── tests/             # unit/  integration/  authz/  concurrency/
│   └── web/
│       ├── package.json
│       ├── src/app/           # (public)/  (patient)/portal/  (staff)/staff/
│       ├── src/features/      # one folder per domain: components, hooks, schemas
│       ├── src/components/    # ui/ (shadcn) and shared/
│       ├── src/lib/           # api client (generated types), auth, format
│       └── tests/  e2e/
└── docs/                      # API notes, runbooks, threat model, ADRs
```

Each backend module:

```
modules/billing/
├── router.py        # HTTP only: parse, authorize, call service, return schema
├── schemas.py       # Pydantic request and response
├── service.py       # business rules; the public interface to other modules
├── repository.py    # queries for this module's own tables
├── models.py        # SQLAlchemy models
└── policies.py      # pure rule functions (easy to unit test)
```

## 4. Backend rules

| Module | Owns |
|---|---|
| identity | accounts, sessions, MFA, roles, scope checks |
| organization | branches, departments, services, prices, settings |
| patient | records, identifiers, links, consent, merges |
| scheduling | sessions, slots, appointments, queue |
| billing | charges, invoices, proofs, payments, refunds, shifts, fiscal |
| clinical | encounters, notes, vitals, diagnoses, allergies, break-glass |
| prescriptions | medicine catalog, interactions, prescriptions |
| laboratory | catalog, orders, samples, results, reports |
| inventory | suppliers, batches, ledger, dispensing, transfers (R3) |
| notifications | templates, delivery, provider adapters |
| reporting | read-only queries and exports |
| audit | append-only events and checkpoints |
| files | upload, scan, access links |

1. A module writes only its own tables. It reaches others through their `service`. An import-linter test enforces this.
2. An action that must succeed together (booking + invoice) lives in `workflows/`, which owns the **one** transaction. Services never commit.
3. Messages go to `outbox_events` in that transaction and are sent after commit.
4. No network call inside a database transaction.
5. Every endpoint passes the central authorization service.
6. Timed jobs are safe to run twice.

### Shared building blocks (avoid repetition)

| Building block | Used for |
|---|---|
| `Repository[T]` base | get by public ID, scoped list, pagination, optimistic lock |
| `StateMachine` | every status model in SRS section 6; writes history |
| `Authorizer` | `require(actor, permission, resource)` and query scope filters |
| `Money` value object | Decimal arithmetic and rounding |
| `Clock` | injectable time; UTC stored, Asia/Karachi for rules and display |
| Adapters | `SmsProvider`, `EmailProvider`, `FileStorage`, `FiscalProvider`, each with a fake for tests |

Use classes where there is state or swappable behaviour, and plain functions for pure rules. Prefer composition; keep inheritance shallow.

## 5. Database

Full table list and columns: SRS section 10. Conventions: internal `BIGINT` IDs, public ULIDs, `created_at` everywhere, `version` on changeable rows, `ON DELETE RESTRICT`, statuses as `VARCHAR` with `CHECK`.

```
organization -> cities -> branches -> departments, rooms
accounts -> role_assignments -> roles -> permissions
patients -> appointments <- doctor_sessions <- doctor_profiles
appointments -> slot_claims, queue_entries, encounters -> note_versions
charge_items -> invoice_lines -> invoices <- payment_allocations <- payments <- cashier_shifts
encounters -> prescriptions, lab_orders -> lab_order_items -> lab_results -> lab_reports
```

Critical mechanics:

| Need | Mechanism |
|---|---|
| No double booking | `UNIQUE (doctor_profile_id, slot_start)` on `slot_claims`; catch the duplicate as `SLOT_TAKEN` |
| Session overlap, patient clash | `SELECT ... FOR UPDATE` on the doctor, then the patient |
| Gap-safe invoice numbers | Lock the `number_sequences` row in the invoice transaction |
| One open shift per cashier | Generated column (cashier ID only while open) with a unique index, since MySQL has no partial indexes |
| Accepted reference once | Same generated-column method on `(account, reference)` |
| Deadlocks | Lock order: doctor, patient, appointment, invoice, sequence. Retry the whole transaction up to 3 times |
| Isolation | `READ COMMITTED`, with explicit row locks |
| Migrations | Alembic; add first, remove in a later release |
| DB users | `migrator` changes schema; `app` cannot, and has only INSERT and SELECT on `audit_events` |

## 6. API

- REST and JSON under `/api/v1`; OpenAPI generated from code and reviewed.
- Groups: `/auth /public /patient /reception /cashier /clinical /lab /pharmacy /admin`.
- Lists: default 25, maximum 100; cursor paging for large sets.
- Updates send `version`; stale gives 409.
- `Idempotency-Key` required for booking, payment, refund, dispensing, transfer; also used for proof acceptance.
- Errors:

```json
{"code": "SLOT_TAKEN", "message": "This slot was just booked.", "request_id": "01J...", "fields": {}}
```

## 7. Authentication and authorization

**Staff:** invite -> password (12+, Argon2id) -> TOTP enrolment -> recovery codes. Sign-in: password, then TOTP, then session.
**Patients:** 6-digit OTP by SMS or email.

- Random opaque session token; only its hash is stored in `sessions`. No JWT, nothing in browser storage.
- Cookie: `__Host-` prefix, `HttpOnly`, `Secure`, `SameSite=Lax`.
- CSRF token in a header on every state-changing request.
- Idle and absolute limits checked server-side (IAM-05). Queue polling does not extend idle time.
- Authorization = permission + scope (organization, city, branch) + ownership or clinical relationship. Loaded per request, so changes apply at once.
- Next.js only hides or shows UI. **The API is the only security boundary.**

## 8. Data flows

**Online booking**
1. `POST /patient/holds` with Idempotency-Key.
2. One transaction: check BR rules, create `Held` appointment and slot claim.
3. Confirm: one transaction changes status, creates charge and invoice, writes outbox.
4. Worker sends SMS and email. A job releases expired holds.

**Payment proof**
1. Upload -> quarantine area -> ClamAV -> clean.
2. Proof `Submitted`; a cashier claims it and checks the bank statement.
3. Accept: one transaction creates payment, allocation, decision, outbox.

**Queue updates:** the screen polls every 5 seconds (meets the 10 second target without websockets).

## 9. Storage

| Data | Where |
|---|---|
| Business records | MySQL |
| Uploads and PDFs | Private S3 bucket; random keys; metadata in `files` |
| Downloads | Permission check, then a 5 minute signed link; only `scan_status = clean` |
| Rate limits, broker | Redis (nothing that cannot be rebuilt) |

## 10. Security

- TLS 1.2+, HSTS, CSP and standard security headers.
- MFA secrets and CNIC encrypted (AES-GCM) with a managed key; keyed HMAC for search.
- Rate limits on sign-in, OTP, booking, upload, search, export.
- Proxy headers: local `scripts/dev.ps1` runs uvicorn with `--no-proxy-headers` so client `X-Forwarded-For` cannot change `request.client.host` (dev rate limits share `127.0.0.1`). In production the reverse proxy must **OVERWRITE** `X-Forwarded-For` (never pass client-supplied values through), and uvicorn trusts only that proxy's IP (`--forwarded-allow-ips=<proxy-ip>`).
- Structured logs with request ID, account, branch, status, duration. **No patient data.**
- Audit is separate from logs: append-only, with a daily hash chain checkpoint.
- Secrets: `.env` locally (ignored by Git); a secret manager in staging and production.
- CI: tests, type checks, dependency, container and secret scans, SBOM.
- Write a threat model in `docs/` during R0.

## 11. Deployment

| Environment | Data |
|---|---|
| Local (Docker Compose) | Invented |
| Staging | Invented |
| Demo | Invented; fake SMS and email adapters |
| Production | Real |

Production: cloud VM in Singapore with proxy, web, api, worker, one scheduler, ClamAV; managed MySQL with point-in-time recovery; Redis with persistence; versioned object storage; backups copied to a second region and account.

Release: pull request -> CI -> merge builds images -> staging -> manual approval -> backup -> production, outside branch hours. Every release has a rollback or forward-fix plan. Targets: RPO 15 minutes, RTO 4 hours; monthly restore drill.

`reference-design/` is listed in `.dockerignore`, excluded from TypeScript, lint and tests, and deleted before production.

## 12. Scalability

API and workers keep no local state. Scale in this order, only when measurements show a need:

1. Indexes and query fixes.
2. More api and worker instances behind a load balancer.
3. Bigger database.
4. Read replica for reports.
