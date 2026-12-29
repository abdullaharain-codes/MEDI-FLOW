# MediFlow Memory

## Now
- Release / phase: R0 / P0.3 Staff identity (part A merged PR #2 `81326b6`; part B1 merged PR #3 `39d1169`; part B2 merged PR #4 `48c7346`; part B3 password reset on `p0.3d-password-reset`)
- Status: in review (B3 review fixes applied on `p0.3d-password-reset` and pushed, not merged)
- Next action: User reviews updated `p0.3d-password-reset` (IAM-06 staff password reset + review fixes) and decides on merge / remaining P0.3 scope (IAM-09 or P0.4).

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
| 2026-12-29 | B1 HIBP outage returns 503 `SERVICE_UNAVAILABLE` (no local fallback list); Q-08 in `requirements.md` updated to match and committed separately ("Record Q-08 decision") | User B1 instruction and B2 review-fix commit instruction. |
| 2026-12-29 | B1 password length, HIBP breach check and Argon2id hash run before any SQL; token row then locked `FOR UPDATE` and re-validated, router alone commits | `architecture.md` rule 4 (no network call inside DB transaction); services never commit. |
| 2026-12-29 | `/accept` deletes and replaces unconfirmed `MfaDevice` rows with AES-GCM-encrypted pyotp secret (AAD `mfa:{account.id}`), leaves `used_at` NULL; `/verify` uses `pyotp.TOTP.verify_and_get_timecode(..., valid_window=1)` for exact `last_used_step` | Deterministic single unconfirmed enrolment; constant-time TOTP match; exact step stored. |
| 2026-12-29 | B1 guards: exact `Origin == settings.app_origin` -> 403; Redis fixed-window `INCR` + `EXPIRE NX` 900s, 10/15 min per IP per endpoint (`mediflow:rate_limit:invite_{accept,verify}:{ip}`) -> 429; `InviteNoStoreMiddleware` sets `Cache-Control: no-store` on all invite responses; `BreachChecker` ABC (`HibpBreachChecker`, stdlib urllib, 5s timeout) via FastAPI dependency | SEC-07, `Cache-Control: no-store`, uniform errors, testable without network. |
| 2026-12-29 | B2 `InvalidCredentials` (401, constant message); active staff account `FOR UPDATE`; failed_count/lock/outbox committed by router on `InvalidCredentials` before re-raise; 5th failure locks 15m + enqueues `staff.lockout_alert`; attempts during lock get 429 `RATE_LIMITED` with `fields.retry_at` | User B2 spec; failure counters must persist despite 401; one alert per lock period. |
| 2026-12-29 | B2 unknown AND ineligible (status != active or type != staff) emails share `_handle_unknown_account`: Redis hash `mediflow:sign_in:unknown_lockout:{sha256(email)}`, atomic `HINCRBY` (`failed_count`), `EXPIRE` 30 days refreshed each failure, 15-min `locked_until` at count 5; expired lock `DELETE` + recount from 1; exactly one dummy Argon2 verify per non-locked try; no DB row changes/outbox | B2 review fix 2-3; DB `failed_count` never expires so Redis TTL must be 30d, not 15m. |
| 2026-12-29 | B2 sessions: SHA-256 token hash in `sessions`, 12h absolute + 15m idle (`last_seen_at` touched and committed by `get_current_session` dependency); CSRF = HMAC-SHA256(raw token, key=HMAC(APP_ENCRYPTION_KEY, `mediflow-session-csrf-key-v1`)); reusable `require_csrf` dependency (Origin + `compare_digest` on UTF-8 bytes so non-ASCII -> 403 not 500); `AuthNoStoreMiddleware` on all `/api/v1/auth`; `SignInRequest` `max_length` email 254, password 256, code 6, recovery_code 64 | IAM-05, SEC-04, SEC-07; `compare_digest(str, str)` raises TypeError on non-ASCII. |
| 2026-12-29 | `scripts/dev.ps1` starts uvicorn with `--no-proxy-headers` and runs `python -m alembic upgrade head` (App Control blocks `alembic.exe`); `architecture.md` §7 records prod reverse proxy must OVERWRITE `X-Forwarded-For` and uvicorn `--forwarded-allow-ips=<proxy-ip>` | B2 review fix 1; dev proxy spoof fixed (one `127.0.0.1` key); `dev.ps1` alembic fix verified in B3. |
| 2026-12-29 | B3 shared password policy `validate_new_password(password, breach_checker) -> str` (length 12-128, HIBP `is_breached`, Argon2id hash) moved to `passwords.py`, used by both `OnboardingService.accept_invite` and `PasswordResetService.confirm_reset` (constants/`validate_password_length` re-exported from `onboarding.py`); `invalid_token_error()` in `onboarding.py` reused for reset confirm | One shared policy function, no copy; identical errors to invite (`422` fields `password`/`token`, `503` on HIBP down); zero SQL before breach check. |
| 2026-12-29 | B3 `POST /password-reset/request` always returns `200 {}` after Origin 403 check: `_enforce_ip_rate_limit` (10/15m, `RateLimited` caught -> `{}`) + `_check_email_rate_limit` (`mediflow:rate_limit:password_reset_email:{sha256(normalized_email)}`, `INCR`/`EXPIRE NX` 900s, max 3, applies to unknown emails, over limit -> `{}`, nothing sent); `POST /password-reset/confirm` IP limit 10/15m -> 429 | IAM-06 anti-enumeration ("Always 200 {} ... over limit still 200 {} and sends nothing"). |
| 2026-12-29 | B3 `PasswordResetService` (`password_reset.py`, never commits): account `FOR UPDATE` in request, consume prior unused `reset` tokens, new `hash_token(new_random_token())` (TTL 30m), link `{app_origin}/staff/reset-password?token=...`, event `staff.password_reset`; confirm locks token row `FOR UPDATE`, updates password hash, consumes reset tokens, revokes all `sessions`, clears `failed_count`/`locked_until`, queues `staff.password_changed`; MFA/recovery codes untouched; no session/cookie issued; both events in `outbox._payload_to_message` | IAM-06 + `requirements.md` IAM-06 note ("Reset ends other sessions; nobody resets their own MFA this way"). |
| 2026-12-30 | B3 review fix: `confirm_reset` revokes sessions and consumes other unused `reset` tokens with single bulk `UPDATE` (`synchronize_session=False`) instead of plain `SELECT` + ORM loop; invalid-link error is `INVALID_LINK_MESSAGE = "This link is invalid or expired."` in `onboarding.py` via `invalid_token_error()` (replaces `INVALID_INVITE_TOKEN_MESSAGE`) | InnoDB bulk `UPDATE` is a current read (not REPEATABLE READ snapshot), catching sessions/reset tokens committed concurrently after account read; one shared link error message for invite and reset. |

## Map of the code
| Area | Path | Notes |
|---|---|---|
| API entry | `apps/api/src/mediflow/main.py` | `create_app` factory (`uvicorn --factory mediflow.main:create_app`) + `/api/v1/health`. |
| API settings | `apps/api/src/mediflow/core/config.py` | Env-validated settings (no real defaults for secrets). |
| API DB | `apps/api/src/mediflow/core/db.py` | SQLAlchemy sync engine (PyMySQL). |
| API health checks | `apps/api/src/mediflow/core/health.py` | MySQL `SELECT 1` + Redis `PING`; logs exception class name only. |
| Dev launcher | `scripts/dev.ps1` | Loads `.env`, guards ports/Redis config, waits for compose `mysql redis`, runs `alembic upgrade head` + `mediflow.core.grants`, then starts API (`--factory mediflow.main:create_app --reload --no-proxy-headers`) + web (`pnpm.cmd`); calls `Stop-Dev` on any failure. |
| Dev stopper | `scripts/stop.ps1` | Stops only MediFlow-owned API/web/Celery worker/beat process trees; never local Redis or MySQL 8.0. |
| Security primitives | `apps/api/src/mediflow/core/security.py` | Argon2id password hashing, SHA-256 token digests, AES-256-GCM encryption, domain-separated HMAC-SHA256 recovery codes. |
| ULID and email | `apps/api/src/mediflow/core/ulid.py`, `core/email.py` | Dependency-free Crockford ULID; `EmailAdapter` interface + `LocalEmailAdapter` writing JSON to `apps/api/.outbox/` (gitignored). |
| Identity models | `apps/api/src/mediflow/modules/identity/models.py` | `accounts`, `mfa_devices`, `recovery_codes`, `sessions`, `auth_tokens`, `outbox_events`; single Alembic migration `e97ac25de1f6_identity_foundation.py`. |
| Identity rules | `apps/api/src/mediflow/modules/identity/service.py`, `outbox.py`, `cli.py` | 48h single-use invite, disable + revoke sessions, transactional outbox publisher, `invite`/`disable` CLI. |
| Invite onboarding API | `apps/api/src/mediflow/modules/identity/router.py`, `onboarding.py`, `schemas.py`, `passwords.py` | `POST /api/v1/auth/invite/accept` and `/verify` (IAM-01, IAM-02); HIBP `BreachChecker`; `OnboardingService` never commits; `AuthNoStoreMiddleware` covers `/api/v1/auth`. |
| Staff sign-in and sessions | `apps/api/src/mediflow/modules/identity/auth.py`, `sessions.py`, `dependencies.py` | `POST /auth/sign-in`, `GET /auth/me`, `POST /auth/sign-out` (uses `require_csrf`); `AuthService`, `SessionService` never commit; reusable `get_current_session` commits `last_seen_at` (IAM-02, IAM-04, IAM-05). |
| Staff password reset | `apps/api/src/mediflow/modules/identity/password_reset.py`, `passwords.py` | `POST /auth/password-reset/request` and `/confirm` (IAM-06); `PasswordResetService` never commits; `validate_new_password` shared password policy. |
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
- api migrate: `cd apps/api; uv run --no-sync python -m alembic upgrade head` (`.exe` blocked by App Control on this PC; `scripts/dev.ps1` now uses `python -m alembic` too)
- api grants: `cd apps/api; uv run --no-sync python -m mediflow.core.grants`
- api dev: `cd apps/api; uv run --no-sync python -m uvicorn --factory mediflow.main:create_app --reload --no-proxy-headers --host 127.0.0.1 --port 8000`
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
- Done: B3 review fixes (2 items only) on `p0.3d-password-reset`: (1) `confirm_reset` bulk `UPDATE` for sessions revocation and other reset-token consumption (`synchronize_session=False`) after test-first concurrency regression test (inserts session + reset token from second DB connection via one-shot `after_cursor_execute` hook right after `confirm_reset`'s account SELECT); (2) renamed `INVALID_INVITE_TOKEN_MESSAGE` -> `INVALID_LINK_MESSAGE = "This link is invalid or expired."` in `onboarding.py` and updated invite/reset tests. Committed, pushed, not merged.
- Verified how: new test failed before fix (`AssertionError: concurrently created session survived password reset`, 1 failed) and passed after (`1 passed`); `ruff check .` (All checks passed), `ruff format --check .` (52 files already formatted), `python -m pytest -q` (126 passed: 46 unit, 80 integration), Docker mypy (`Success: no issues found in 49 source files`).
- Left unfinished: No UI for reset link (`/staff/reset-password` page belongs to web UI phase); no password-reset audit events (P0.5); MFA reset by higher role deferred to P0.4 (`phases.md`). Local dev stack from earlier session is still running (`--no-proxy-headers`, hot reload).
