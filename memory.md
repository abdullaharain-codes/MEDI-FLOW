# MediFlow Memory

## Now
- Release / phase: R0 / P0.3 Staff identity (part A merged via PR #2 `81326b6`; part B1 invite accept/verify API on `p0.3b-auth-api`)
- Status: in progress
- Next action: User reviews P0.3 part B1 on `p0.3b-auth-api` (IAM-01/IAM-02 invite accept + TOTP verify endpoints; CI checked on pushed commit) and decides on merge / remaining P0.3 part B scope.

## Tracker
- [x] P0.1 Setup
- [x] P0.2 CI and core
- [ ] P0.3 Staff identity
- [ ] P0.4 Permissions
- [ ] P0.5 Audit
- [ ] P0.6 Organization
- [ ] P0.7 Files and operations
- [ ] P1.1 Catalog and settings
- [ ] P1.2 Doctors and sessions
- [ ] P1.3 Patients
- [ ] P1.4 Billing core
- [ ] P1.5 Booking
- [ ] P1.6 Shifts and payments
- [ ] P1.7 Check-in and queue
- [ ] P1.8 Proofs
- [ ] P1.9 Changes and refunds
- [ ] P1.10 Website and portal
- [ ] P1.11 Messages, reports, import
- [ ] P2.1 Clinical access
- [ ] P2.2 Encounters
- [ ] P2.3 Diagnoses and history
- [ ] P2.4 Prescriptions
- [ ] P2.5 Lab catalog and orders
- [ ] P2.6 Samples
- [ ] P2.7 Results and reports
- [ ] P2.8 Records and close-out

## Decisions
| Date | Decision | Why |
|---|---|---|
| 2026-12-25 | SRS source file is `MediFlow-SRS.md` (not `SRS.md`) | User confirmed; `SRS.md` is absent in repo. |
| 2026-12-25 | Local infra runs in Docker Compose: MySQL 8.4, Redis, SeaweedFS, ClamAV | P0.1 local setup; matches approved stack. |
| 2026-12-25 | MySQL published on `127.0.0.1:3307`, Redis on `127.0.0.1:6380`; local MySQL 8.0 on 3306 and local Redis on 6379 are never used/touched | Avoid conflict with existing local services. |
| 2026-12-25 | MySQL init creates `mediflow` + `mediflow_test`; users `mediflow_migrator` (ALL+GRANT OPTION on both DBs) and `mediflow_app` (SELECT only for now), host `%`, passwords from env | Local dev least-privilege baseline; app gets only needed rights in P0.1. |
| 2026-12-25 | API/web/worker/scheduler run on host with hot reload; Celery worker uses `--pool=solo` | Windows-friendly local dev; no Caddy locally. |
| 2026-12-25 | Next.js rewrites `/api/*` to FastAPI (`API_PROXY_TARGET`) | No Caddy locally; same-origin browser calls. |
| 2026-12-25 | Use Node 24 LTS (`v24.18.0`), pnpm 12, uv 0.14, Python 3.14.11; plain `uv` commands (no machine-specific paths in repo) | User instruction; reproducible local setup. |
| 2026-12-25 | Pin `cryptography==51.0.1` for PyMySQL MySQL 8.4 `caching_sha2_password` support | User instruction; required for MySQL 8.4 auth. |
| 2026-12-25 | SeaweedFS publishes only `127.0.0.1:8333` (S3) in P0.1 | User instruction; minimize exposed ports. |
| 2026-12-25 | `scripts/dev.ps1` is the single local start command: loads `.env`, validates ports 8000/3000 free and `REDIS_URL` port/password vs `REDIS_PASSWORD`, starts containers + API + web | Prevents stale port 8000 / port 6379 mismatch causing Redis Unavailable. |
| 2026-12-25 | Health check logs only the failed dependency's exception class name; response stays status-only (no URLs, passwords, tracebacks) | P0.1 diagnostics without leaking secrets. |
| 2026-12-25 | Keep ESLint 10 only if `pnpm lint` runs clean with `eslint-config-next`; stop and report before changing versions if plugin crashes | User instruction; avoid silent toolchain drift. |
| 2026-12-27 | `scripts/dev.ps1` launches `pnpm.cmd` (not `pnpm.ps1`), stops everything it started if API/web fails or exits, and uses 10s health request timeouts | PowerShell 5.1 `Start-Process` cannot run `pnpm.ps1`; localhost proxy health can exceed 2s under load. |
| 2026-12-27 | `ValidationFailed` always returns HTTP 422 | SRS 11.2 allows 400 / 422; one status per error code. |
| 2026-12-27 | CI copies `.env.example` to `.env`, runs `docker compose up -d --wait mysql redis`, and exports `.env`; grants CLI targets `mediflow`, test grants on `mediflow_test` are verified by `pytest -m integration` | No real secrets in CI; both databases converge without extra CLI flags. |
| 2026-12-27 | SBOM: API via `uv export --frozen --format cyclonedx1.5`, web via Trivy CycloneDX; do not add `cyclonedx-bom` | Native exports, no extra dependency. |
| 2026-12-27 | All workflow actions pinned by full commit SHA (peeled annotated tags where needed); gitleaks 8.30.1 pinned by image digest; Trivy installed via release tag `v0.77.0` | Supply-chain pinning; `setup-trivy` requires the `v`-prefixed release tag. |
| 2026-12-28 | P0.3 part A built on `p0.2-ci-core` (`aece549`), not `origin/main` (P0.1); `argon2-cffi==25.1.0` and `pyotp==2.12.5` pinned (MIT, latest PyPI) | `core/base.py`, `migrations/env.py`, redacting logging and CI exist only on P0.2 branch. |
| 2026-12-28 | `APP_ENCRYPTION_KEY` is required 64 hex chars (32 bytes) in `Settings`; `.env.example` keeps `change-me-encryption-key`; tests generate their own runtime key in `tests/conftest.py` | AES-256-GCM and HMAC-SHA256 need a validated key; CI green with placeholders and no real secret in git. |
| 2026-12-28 | Raw tokens/links never stored: SHA-256 digests in `auth_tokens`/`sessions`, AES-GCM encrypted outbox payload written in caller's transaction, payload cleared after send or final failure | SRS security; beat publishes every 10s with `FOR UPDATE SKIP LOCKED` and max 5 attempts; logs redacted. |
| 2026-12-28 | `Base.__table_args__` return type widened to accept constraint tuples or options dict | Allows `CheckConstraint` tuples on identity models while keeping `TABLE_OPTIONS` default. |
| 2026-12-29 | `UTC_DATETIME_6` is `UTCDateTime6` (`TypeDecorator[datetime]`, `cache_ok=True`, MySQL `DATETIME(fsp=6)`): bind rejects naive (`ValueError`), converts to UTC and strips tzinfo; result returns aware UTC | Prevents naive/aware mismatch without a new migration (`alembic check` reports no changes). |
| 2026-12-29 | `invite_staff` re-invites `invited` staff accounts on the same row (consumes unused invite tokens) and raises `ValueError` for active/disabled or non-staff; `disable_account` also consumes all unused `auth_tokens` | Review findings 1 and 3; prevents duplicate-email `IntegrityError` and stale token reuse. |
| 2026-12-29 | Celery `publish_outbox` uses `LocalEmailAdapter` only when `app_env == "local"` and raises `RuntimeError` first otherwise; `publish_pending` marks max-attempt rows idle >5 min as failed and clears payload before claiming | Prevents silent file-only email delivery outside local and stuck rows lingering forever after worker crash on 5th attempt. |
| 2026-12-29 | B1 HIBP outage returns 503 `SERVICE_UNAVAILABLE` (new `ServiceUnavailable` DomainError) per explicit B1 task spec, overriding `requirements.md` Q-08 "local list if it is down" | User B1 instruction; no local breached-password list invented. Flagged in task report for Q-08 decision. |
| 2026-12-29 | B1 password length, HIBP breach check and Argon2id hash run before any SQL; token row then locked `FOR UPDATE` and re-validated, router alone commits | `architecture.md` rule 4 (no network call inside DB transaction); services never commit. |
| 2026-12-29 | `/accept` deletes and replaces unconfirmed `MfaDevice` rows with AES-GCM-encrypted pyotp secret (AAD `mfa:{account.id}`), leaves `used_at` NULL; `/verify` uses `pyotp.TOTP.verify_and_get_timecode(..., valid_window=1)` for exact `last_used_step` | Deterministic single unconfirmed enrolment; constant-time TOTP match; exact step stored. |
| 2026-12-29 | B1 guards: exact `Origin == settings.app_origin` -> 403; Redis fixed-window `INCR` + `EXPIRE NX` 900s, 10/15 min per IP per endpoint (`mediflow:rate_limit:invite_{accept,verify}:{ip}`) -> 429; `InviteNoStoreMiddleware` sets `Cache-Control: no-store` on all invite responses; `BreachChecker` ABC (`HibpBreachChecker`, stdlib urllib, 5s timeout) via FastAPI dependency | SEC-07, `Cache-Control: no-store`, uniform errors, testable without network. |

## Map of the code
| Area | Path | Notes |
|---|---|---|
| API entry | `apps/api/src/mediflow/main.py` | `create_app` factory (`uvicorn --factory mediflow.main:create_app`) + `/api/v1/health`. |
| API settings | `apps/api/src/mediflow/core/config.py` | Env-validated settings (no real defaults for secrets). |
| API DB | `apps/api/src/mediflow/core/db.py` | SQLAlchemy sync engine (PyMySQL). |
| API health checks | `apps/api/src/mediflow/core/health.py` | MySQL `SELECT 1` + Redis `PING`; logs exception class name only. |
| Dev launcher | `scripts/dev.ps1` | Loads `.env`, guards ports/Redis config, waits for compose `mysql redis`, runs `alembic upgrade head` + `mediflow.core.grants`, then starts API (`--factory mediflow.main:create_app`) + web (`pnpm.cmd`); calls `Stop-Dev` on any failure. |
| Dev stopper | `scripts/stop.ps1` | Stops only MediFlow-owned API/web/Celery worker/beat process trees; never local Redis or MySQL 8.0. |
| Security primitives | `apps/api/src/mediflow/core/security.py` | Argon2id password hashing, SHA-256 token digests, AES-256-GCM encryption, domain-separated HMAC-SHA256 recovery codes. |
| ULID and email | `apps/api/src/mediflow/core/ulid.py`, `core/email.py` | Dependency-free Crockford ULID; `EmailAdapter` interface + `LocalEmailAdapter` writing JSON to `apps/api/.outbox/` (gitignored). |
| Identity models | `apps/api/src/mediflow/modules/identity/models.py` | `accounts`, `mfa_devices`, `recovery_codes`, `sessions`, `auth_tokens`, `outbox_events`; single Alembic migration `e97ac25de1f6_identity_foundation.py`. |
| Identity rules | `apps/api/src/mediflow/modules/identity/service.py`, `outbox.py`, `cli.py` | 48h single-use invite, disable + revoke sessions, transactional outbox publisher, `invite`/`disable` CLI. |
| Invite onboarding API | `apps/api/src/mediflow/modules/identity/router.py`, `onboarding.py`, `schemas.py`, `passwords.py` | `POST /api/v1/auth/invite/accept` and `/verify` (IAM-01, IAM-02); HIBP `BreachChecker`; `OnboardingService` never commits. |
| Celery worker/beat | `apps/api/src/mediflow/worker.py`, `celery_app.py` | `mediflow.publish_outbox` beat every 10s; redacted JSON logs on `celery*` loggers; `--pool=solo`. |
| Identity tests | `apps/api/tests/unit/test_security.py`, `tests/integration/test_identity_foundation.py` | Settings key validation, ULID, crypto, redacting logs, migration up/down/up, unique email + MySQL 3819 check, no raw token in DB, outbox send/retry, disable revokes sessions. |
| Worker stub | `apps/api/src/mediflow/celery_app.py`, `worker.py` | `celery_app = create_celery_app()` entrypoint (`celery -A mediflow.celery_app.celery_app worker --pool=solo` / `beat`); broker/backend from env. |
| API tests | `apps/api/tests/integration/test_health.py` | Real health endpoint test (ok + degraded). |
| Web app | `apps/web/src/app/page.tsx` | Health status page (loading/ok/degraded/error). |
| Web test | `apps/web/tests/page.test.tsx` | Vitest + Testing Library page test. |
| Compose | `docker-compose.yml` | MySQL/Redis/SeaweedFS/ClamAV with health checks. |
| MySQL init | `infra/mysql/init/01-init.sh` | Creates DBs/users; passwords from env. |
| CI workflow | `.github/workflows/ci.yml` | SHA-pinned `api`, `web`, `security`, `sbom` jobs on push/PR. |
| Secret-scan allowlist | `.gitleaks.toml` | Allows only exact `change-me-*` placeholders in `.env.example`. |
| Core errors | `apps/api/src/mediflow/core/errors.py` | `ValidationFailed` (422), structured error responses. |
| Core logging | `apps/api/src/mediflow/core/logging.py` | `JsonHandler` with `RedactingFilter` on `record.getMessage()`, uvicorn loggers routed to redacted handler. |
| Core request ID | `apps/api/src/mediflow/core/request_id.py` | `RequestContextMiddleware` catches unhandled exceptions: safe 500 before response start; after start logs exception class name only and sends no second response. |
| Core DB and grants | `apps/api/src/mediflow/core/db.py`, `grants.py` | `assert_mediflow_database`, `derive_test_migrator_url`, repeatable grants CLI. |
| API test harness | `apps/api/tests/conftest.py`, `tests/integration/` | Loads root `.env`, restricts DDL/grants to `mediflow_test`, `unit` and `integration` markers. |

## Commands
- start everything: `powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1` (loads `.env`, guards ports 8000/3000 and `REDIS_URL`, starts compose + API + web)
- start infra only: `docker compose --env-file .env up -d`
- api deps: `cd apps/api; $env:UV_PYTHON_PREFERENCE = "only-system"; uv sync --frozen --dev` (system Python 3.14.11, not uv-managed)
- api migrate: `cd apps/api; uv run --no-sync alembic upgrade head`
- api grants: `cd apps/api; uv run --no-sync python -m mediflow.core.grants`
- api dev: `cd apps/api; uv run --no-sync uvicorn --factory mediflow.main:create_app --reload --host 127.0.0.1 --port 8000`
- worker: `cd apps/api; uv run --no-sync celery -A mediflow.celery_app.celery_app worker --pool=solo --loglevel=INFO`
- scheduler: `cd apps/api; uv run --no-sync celery -A mediflow.celery_app.celery_app beat --loglevel=INFO`
- web deps: `cd apps/web; pnpm install`
- web dev: `cd apps/web; pnpm dev`
- api test: `cd apps/api; uv run --no-sync python -m pytest -q` (use `python -m`; `pytest.exe` is blocked by Windows Application Control)
- api unit tests: `cd apps/api; uv run --no-sync python -m pytest -m unit`
- api integration tests: `cd apps/api; uv run --no-sync python -m pytest -m integration`
- api lint: `cd apps/api; uv run --no-sync ruff check .`
- api format check: `cd apps/api; uv run --no-sync ruff format --check .`
- api types (local; blocked on this machine by Windows Application Control): `cd apps/api; uv run --no-sync mypy`
- identity invite CLI: load `.env` into process env, then `cd apps/api; uv run --no-sync python -m mediflow.modules.identity.cli invite --email test@example.com`
- identity disable CLI: `cd apps/api; uv run --no-sync python -m mediflow.modules.identity.cli disable --email test@example.com`
- stop dev processes: `powershell -ExecutionPolicy Bypass -File .\scripts\stop.ps1`
- api types (verified in Docker): `cd D:\mediflow; docker run --rm -v "${PWD}:/work" -w /work/apps/api python:3.14.11-slim sh -lc "pip install --quiet uv==0.14.0 && UV_PROJECT_ENVIRONMENT=/tmp/api-venv uv sync --dev --python python3 --python-preference only-system --frozen && /tmp/api-venv/bin/python -m mypy"`
- web lint: `cd apps/web; pnpm lint`
- web typecheck: `cd apps/web; pnpm typecheck`
- web test: `cd apps/web; pnpm test`

## Known issues and blockers
| Severity | Issue | Phase |
|---|---|---|
| Medium | uv-managed Python 3.14.11 is blocked by Windows Application Control on this machine (`os error 4551`); use system Python 3.14.11 with `UV_PYTHON_PREFERENCE=only-system`. | P0.1 |
| Medium | Local `mypy` is blocked by Windows Application Control; run mypy in Docker (`python:3.14.11-slim`, `UV_PROJECT_ENVIRONMENT=/tmp/api-venv`). | P0.1 |
| Medium | `pytest.exe` and `alembic.exe` are blocked by Windows Application Control; use `uv run --no-sync python -m pytest` and `uv run --no-sync python -m alembic`. | P0.3 |
| Low | ESLint 10 peer warnings from `eslint-config-next@16.5.3` plugins (declare support up to eslint 9) but `pnpm lint` runs clean; kept per instruction. | P0.1 |
| Medium | grants give full write access to any table not named audit_*; review append-only tables in P0.5 | P0.5 |

## Last session
- Done: Implemented P0.3 part B1 staff invite accept/verify API on `p0.3b-auth-api` (branched from `origin/main` `81326b6` containing `7cdb498`). Added `router.py`, `onboarding.py`, `schemas.py`, `passwords.py`, `ServiceUnavailable` in `core/errors.py`, registration + `InviteNoStoreMiddleware` in `main.py`, and 39 new tests (29 integration, 9 HIBP unit + 1 `test_errors.py` case). No migration, no new dependencies, not merged.
- Verified how: `ruff check .` (All checks passed), `ruff format --check .` (46 files already formatted), `python -m pytest` (95 passed: 45 unit, 50 integration), `-m unit` (45 passed) and `-m integration` (50 passed), Docker mypy (`Success: no issues found in 43 source files`), `python -m alembic check` (`No new upgrade operations detected.`).
- Left unfinished: No sign-in, session, CSRF, lockout or password-reset endpoints; no UI; no audit events (P0.5); no local breached-password fallback list (Q-08 conflict flagged). Live HIBP network never called in tests (all mocked). Dev worker/beat processes from earlier sessions still run pre-B1 code against dev DB `mediflow` only. Local `mypy`/`pytest.exe`/`alembic.exe` blocked by Windows App Control.
