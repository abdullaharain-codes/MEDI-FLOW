# MediFlow Memory

## Now
- Release / phase: R0 / P0.3 Staff identity (part A merged PR #2 `81326b6`; part B1 merged PR #3 `39d1169`; part B2 merged PR #4 `48c7346`; part B3 password reset merged PR #5 `a439925`; part C1 staff auth UI on `p0.3e-staff-auth-ui` with `origin/main` `a439925` merged into it via merge commit, no rebase)
- Status: in review (B3 and C1 integrated on `p0.3e-staff-auth-ui` and pushed to origin; branch not merged into `main`)
- Next action: User reviews `p0.3e-staff-auth-ui` (and GitHub CI run) and merges into `main`. Remaining P0.3 scope: password-reset UI (`/staff/reset-password`, IAM-06) and IAM-09.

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
| 2026-12-30 | C1 `p0.3e-staff-auth-ui` originally branched from `origin/main` `48c7346` (post-B2, pre-B3); routes `/staff/accept-invite`, `/staff/sign-in`, `/staff`; `/` health page unchanged; no `/staff/invite` alias | `identity/service.py` builds real links as `${app_origin}/staff/accept-invite?token=...`; `design.md` S-02 later updated to match with user approval. |
| 2026-12-30 | C1 exact-pinned deps: `@radix-ui/react-checkbox@1.4.8` (MIT), `@radix-ui/react-label@2.1.23` (MIT), `class-variance-authority@0.7.1` (Apache-2.0), `clsx@2.1.1` (MIT), `tailwind-merge@3.7.3` (MIT), `react-hook-form@7.94.0` (MIT), `zod@4.6.7` (MIT), `qrcode.react@4.2.0` (ISC, bundles MIT `qrcodegen`, 0 runtime deps, maintained: repo push 2026-11-19, npm 4.2.0 on 2024-12-11) | Only approved libs (shadcn/ui Radix pieces used, RHF, Zod) plus user-approved `qrcode.react`. Own `createZodResolver` and inline SVG checkbox indicator avoid unapproved `@hookform/resolvers`/`lucide-react`; no TanStack Query or `openapi-typescript` added. |
| 2026-12-30 | C1 typed same-origin client `src/lib/api.ts` calls `/api/v1/*` (`credentials: "same-origin"`, `cache: "no-store"`), parses `{code,message,request_id,fields}` (+ `x-request-id` header fallback); CSRF only in module-level memory (set from `signIn`/`getMe`, cleared on `signOut`/401), sent as `X-CSRF-Token` on sign-out | No `localStorage`/`sessionStorage`. Full-page reload on `/staff` rehydrates CSRF via single `/auth/me`, so Sign out after reload still passes `require_csrf` (browser-verified). |
| 2026-12-30 | C1 invite token read once (`useSyncExternalStore`), stripped via two-step effect: (1) native `History.prototype.replaceState.call(window.history, null, "", pathname)` then (2) `router.replace(pathname, { scroll: false })` | Native-only leaves Next `history.state` null so Next `handlePopState` ignores Back (`!state`); Next patched replaceState alone can re-attach token-bearing `__PRIVATE_NEXTJS_INTERNALS_TREE`. Two-step keeps URL, `history.state` (`__NA: true`, empty search) and Back clean. Back after onboarding lands on tokenless `/staff/accept-invite` showing link-unavailable, never recovery codes. |
| 2026-12-30 | C1 `cn()` uses `extendTailwindMerge` (`src/lib/utils.ts`) registering `text` theme keys `page-title`, `section`, custom colors and radii; `ErrorSummary` is sole `role="alert"` summary (RHF default focuses first invalid field on client validation, summary ref focused on API failure) | Default `twMerge` treated `text-page-title` as font-size conflicting with `text-foreground` and dropped it (caught by Chrome computed-style probe; regression test `tests/utils.test.ts`). |
| 2026-12-30 | `SessionLock` overlay (`design.md` §5) deferred to first data-entry screen | C1 has no clinical/billing data-entry screen (`/staff` shows email + Sign out); auth forms keep typed input in RHF state on errors and never store it in web storage. |
| 2026-12-30 | C1 UI displays server `message` and `fields.token` dynamically (no hardcoded invite error text); `origin/main` `a439925` (B3) later merged into `p0.3e-staff-auth-ui` by merge commit (no rebase) per user instruction | Works with both B1 `"Invite link is invalid or expired."` and B3 `"This link is invalid or expired."` without UI changes; merge brings B3's `python -m alembic` `dev.ps1` fix onto the branch. |
| 2026-12-30 | `design.md` S-02 route changed `/staff/invite` -> `/staff/accept-invite` (user explicitly approved this `design.md` edit) | Aligns S-02 with real backend invite link and C1 route; no alias route added. |

## Map of the code
| Area | Path | Notes |
|---|---|---|
| API entry | `apps/api/src/mediflow/main.py` | `create_app` factory (`uvicorn --factory mediflow.main:create_app`) + `/api/v1/health`. |
| API settings | `apps/api/src/mediflow/core/config.py` | Env-validated settings (no real defaults for secrets). |
| API DB | `apps/api/src/mediflow/core/db.py` | SQLAlchemy sync engine (PyMySQL); `assert_mediflow_database`, `derive_test_migrator_url`. |
| API health checks | `apps/api/src/mediflow/core/health.py` | MySQL `SELECT 1` + Redis `PING`; logs exception class name only. |
| Dev launcher | `scripts/dev.ps1` | Loads `.env`, guards ports/Redis config, waits for compose `mysql redis`, runs `python -m alembic upgrade head` + `mediflow.core.grants`, then starts API (`--factory mediflow.main:create_app --reload --no-proxy-headers`) + web (`pnpm.cmd`); calls `Stop-Dev` on any failure. |
| Dev stopper | `scripts/stop.ps1` | Stops only MediFlow-owned API/web/Celery worker/beat process trees; never local Redis or MySQL 8.0. |
| Security primitives | `apps/api/src/mediflow/core/security.py` | Argon2id password hashing, SHA-256 token digests, AES-256-GCM encryption, domain-separated HMAC-SHA256 recovery codes. |
| ULID and email | `apps/api/src/mediflow/core/ulid.py`, `core/email.py` | Dependency-free Crockford ULID; `EmailAdapter` interface + `LocalEmailAdapter` writing JSON to `apps/api/.outbox/` (gitignored). |
| Identity models | `apps/api/src/mediflow/modules/identity/models.py` | `accounts`, `mfa_devices`, `recovery_codes`, `sessions`, `auth_tokens`, `outbox_events`; single Alembic migration `e97ac25de1f6_identity_foundation.py`. |
| Identity rules | `apps/api/src/mediflow/modules/identity/service.py`, `outbox.py`, `cli.py` | 48h single-use invite (`/staff/accept-invite?token=`), disable + revoke sessions, transactional outbox publisher (`_payload_to_message` covers invite, lockout, reset events), `invite`/`disable` CLI. |
| Invite onboarding API | `apps/api/src/mediflow/modules/identity/router.py`, `onboarding.py`, `schemas.py`, `passwords.py` | `POST /api/v1/auth/invite/accept` and `/verify` (IAM-01, IAM-02); HIBP `BreachChecker`; shared `validate_new_password` and `invalid_token_error` (`INVALID_LINK_MESSAGE`); services never commit; `AuthNoStoreMiddleware` covers `/api/v1/auth`. |
| Staff sign-in and sessions | `apps/api/src/mediflow/modules/identity/auth.py`, `sessions.py`, `dependencies.py` | `POST /auth/sign-in`, `GET /auth/me`, `POST /auth/sign-out` (uses `require_csrf`); `AuthService`, `SessionService` never commit; reusable `get_current_session` commits `last_seen_at` (IAM-02, IAM-04, IAM-05). |
| Staff password reset | `apps/api/src/mediflow/modules/identity/password_reset.py`, `passwords.py` | `POST /auth/password-reset/request` and `/confirm` (IAM-06); `PasswordResetService` never commits; `validate_new_password` shared password policy. |
| Celery worker/beat | `apps/api/src/mediflow/worker.py`, `celery_app.py` | `mediflow.publish_outbox` beat every 10s; `celery_app = create_celery_app()` entrypoint; redacted JSON logs on `celery*` loggers; `--pool=solo`; broker/backend from env. |
| Identity/API tests & harness | `apps/api/tests/conftest.py`, `tests/unit/`, `tests/integration/` | Loads root `.env`, DDL/grants restricted to `mediflow_test`, `unit` and `integration` markers; covers security/ULID/crypto/logs, migration up/down/up, invites, sign-in/sessions/lockout, CSRF, password reset (incl. concurrency), health (ok + degraded). |
| Web pages | `apps/web/src/app/{page.tsx,staff/page.tsx,staff/sign-in/page.tsx,staff/accept-invite/page.tsx}` | `/` P0.1 health page (`page.tsx` + `tests/page.test.tsx`); `/staff` (IAM-04/05 session view + sign-out), `/staff/sign-in` (IAM-04/05), `/staff/accept-invite` (IAM-01/02). |
| Web staff features | `apps/web/src/features/staff/` | `accept-invite-flow.tsx` (3-step token->password/QR/verify->recovery codes), `sign-in-form.tsx` (code XOR recovery code), `staff-session-panel.tsx` (one `/me`, no polling), `schemas.ts` (12–128 password, payload builder), `errors.ts` (`presentFailure`, local `retry_at`). |
| Web API client & strings | `apps/web/src/lib/{api,messages,utils,zod-resolver}.ts` | Same-origin `/api/v1` client + memory-only CSRF; all UI strings in `messages.ts`; themed `cn()`; RHF-Zod resolver. |
| Web UI primitives & shell | `apps/web/src/components/{ui,shared}/`, `apps/web/src/app/{globals.css,layout.tsx}` | shadcn/ui button/input/label/card/checkbox (`components.json`), `FormField`, `ErrorSummary`, `AuthShell`; §10 tokens + `next/font` Inter. |
| Web auth tests | `apps/web/tests/{api-client,password-rules,sign-in-second-factor,sign-in-errors,accept-invite,staff-session,utils,page}.*` | Vitest + Testing Library (40 tests across 8 files incl. untouched `page.test.tsx`). |
| Compose / init / CI | `docker-compose.yml`, `infra/mysql/init/01-init.sh`, `.github/workflows/ci.yml`, `.gitleaks.toml` | MySQL/Redis/SeaweedFS/ClamAV on dev ports; DB/users init; SHA-pinned `api`, `web`, `security`, `sbom` jobs on push/PR; Gitleaks allowlist only `.env.example` `change-me-*`. |
| Core errors / logging / request ID | `apps/api/src/mediflow/core/{errors,logging,request_id}.py` | `ValidationFailed` (422) + SRS 11.2 body; `JsonHandler` + `RedactingFilter`; `RequestContextMiddleware` safe 500 with request ID (logs class name only after response start). |

## Commands
- start everything: `powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1` (loads `.env`, guards ports 8000/3000 and `REDIS_URL`, starts compose + API + web; uses `python -m alembic` so App Control safe)
- start infra only: `docker compose --env-file .env up -d`
- api deps: `cd apps/api; $env:UV_PYTHON_PREFERENCE = "only-system"; uv sync --frozen --dev` (system Python 3.14.11, not uv-managed)
- api migrate: `cd apps/api; uv run --no-sync python -m alembic upgrade head` (`.exe` blocked by App Control on this PC; `scripts/dev.ps1` uses `python -m alembic` too)
- api grants: `cd apps/api; uv run --no-sync python -m mediflow.core.grants`
- api dev: `cd apps/api; uv run --no-sync python -m uvicorn --factory mediflow.main:create_app --reload --no-proxy-headers --host 127.0.0.1 --port 8000`
- worker: `cd apps/api; uv run --no-sync python -m celery -A mediflow.celery_app.celery_app worker --pool=solo --loglevel=INFO`
- scheduler: `cd apps/api; uv run --no-sync python -m celery -A mediflow.celery_app.celery_app beat --loglevel=INFO`
- web deps: `cd apps/web; pnpm install` (`pnpm install --frozen-lockfile` in CI)
- web dev: `cd apps/web; pnpm dev` (serves `127.0.0.1:3000`; open `http://localhost:3000` so cookies/Origin match `APP_ORIGIN`)
- api test: `cd apps/api; uv run --no-sync python -m pytest -q` (`-m unit` or `-m integration` for subsets; `pytest.exe` blocked by App Control)
- api lint / format: `cd apps/api; uv run --no-sync ruff check .` and `uv run --no-sync ruff format --check .`
- api types: local `mypy` blocked by App Control; Docker: `docker run --rm -v "${PWD}:/work" -w /work/apps/api python:3.14.11-slim sh -lc "pip install --quiet uv==0.14.0 && UV_PROJECT_ENVIRONMENT=/tmp/api-venv uv sync --dev --python python3 --python-preference only-system --frozen && /tmp/api-venv/bin/python -m mypy"` (from `D:\mediflow`)
- identity CLI: load `.env` into process env, then `cd apps/api; uv run --no-sync python -m mediflow.modules.identity.cli invite --email test@example.com` (or `disable --email test@example.com`)
- stop dev processes: `powershell -ExecutionPolicy Bypass -File .\scripts\stop.ps1` (verify child `python -m celery` processes also exited)
- web lint / typecheck / test / build: `cd apps/web; pnpm lint` / `pnpm typecheck` / `pnpm test` / `pnpm build`
- web audit: `cd apps/web; pnpm audit --audit-level=high`

## Known issues and blockers
| Severity | Issue | Phase |
|---|---|---|
| Medium | uv-managed Python 3.14.11 is blocked by Windows Application Control on this machine (`os error 4551`); use system Python 3.14.11 with `UV_PYTHON_PREFERENCE=only-system`. | P0.1 |
| Medium | Local `mypy` is blocked by Windows Application Control; run mypy in Docker (`python:3.14.11-slim`, `UV_PROJECT_ENVIRONMENT=/tmp/api-venv`). | P0.1 |
| Medium | `pytest.exe` and `alembic.exe` are blocked by Windows Application Control; use `uv run --no-sync python -m pytest` and `uv run --no-sync python -m alembic`. | P0.3 |
| Low | ESLint 10 peer warnings from `eslint-config-next@16.5.3` plugins (declare support up to eslint 9) but `pnpm lint` runs clean; kept per instruction. | P0.1 |
| Medium | grants give full write access to any table not named audit_*; review append-only tables in P0.5 | P0.5 |
| Low | `SessionLock` overlay deferred to first data-entry screen; `/staff` has no idle-lock overlay yet. | P0.3+ |
| Low | `/staff/reset-password` UI (IAM-06) not built yet; B3 backend links to `{app_origin}/staff/reset-password?token=...` so reset links currently hit Next 404 until that page exists. | P0.3 |
| Low | `scripts/stop.ps1` exited `-1` (`4294967295`) on 2026-12-30 C1 run and left manual-launcher `python -m celery` child processes running (cleaned manually). Scripts left unedited. | P0.1 |
| Low | `gh` CLI is not installed on this PC; CI runs after push must be checked via GitHub API/web UI. | P0.2 |

## Last session
- Done (B3 on `p0.3d-password-reset`, merged to `main` as PR #5 `a439925`): `confirm_reset` bulk `UPDATE` (`synchronize_session=False`) for session revocation and other reset-token consumption after test-first concurrency regression test; `INVALID_INVITE_TOKEN_MESSAGE` renamed to `INVALID_LINK_MESSAGE = "This link is invalid or expired."` in `onboarding.py` via `invalid_token_error()`. B3 left unfinished: no UI for `/staff/reset-password`, no password-reset audit events (P0.5), MFA reset by higher role deferred to P0.4.
- Done (C1 on `p0.3e-staff-auth-ui`, commit `7999382`): Built staff auth UI for IAM-01, IAM-02, IAM-04, IAM-05 in `apps/web` (`/staff/accept-invite` 3-step flow with QR `qrcode.react`, manual secret, 10 one-time recovery codes with copy/print + checkbox gate; `/staff/sign-in` with authenticator OR recovery code and 401/429-with-and-without-`retry_at`/422/network handling; `/staff` single `/auth/me` + Sign out with in-memory CSRF; `/` health page untouched). Browser-verified in real Chrome 24/24 E2E + 12/12 computed-style/a11y/HIBP-422 checks (`__Host-` `Secure` cookie stored/sent on `http://localhost`, CSRF sign-out 200 after reload, real lockout and HIBP 422); test data cleaned; dev stack stopped. Some edge cases unit-tested in Vitest only (sign-in 429 without `retry_at`, network error, non-token 422 on sign-in, wrong-Origin 403). Screenshot visual viewing not possible with this model (no image input).
- Done (merge `origin/main` `a439925` into `p0.3e-staff-auth-ui`, no rebase, user instruction): Resolved `memory.md` conflict keeping both B3 and C1 entries; changed `design.md` S-02 route to `/staff/accept-invite` with explicit user approval; no other hand edits. Verified after merge: `pnpm install --frozen-lockfile` exit 0, `pnpm lint` exit 0, `pnpm typecheck` exit 0, `pnpm test` 8 files / 40 tests passed (exit 0), `pnpm build` exit 0 (static routes `/`, `/_not-found`, `/staff`, `/staff/accept-invite`, `/staff/sign-in`), API `uv run --no-sync python -m pytest -q` 126 passed, 4 warnings in 80.78s (exit 0).
