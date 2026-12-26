# MediFlow Memory

## Now
- Release / phase: R0 / P0.1 Setup
- Status: in progress
- Next action: User reviews P0.1 verification results and confirms the P0.1 gate (checkbox stays unticked until confirmed). `.env` is already correct.

## Tracker
- [ ] P0.1 Setup
- [ ] P0.2 CI and core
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

## Map of the code
| Area | Path | Notes |
|---|---|---|
| API entry | `apps/api/src/mediflow/main.py` | FastAPI app factory + `/api/v1/health`. |
| API settings | `apps/api/src/mediflow/core/config.py` | Env-validated settings (no real defaults for secrets). |
| API DB | `apps/api/src/mediflow/core/db.py` | SQLAlchemy sync engine (PyMySQL). |
| API health checks | `apps/api/src/mediflow/core/health.py` | MySQL `SELECT 1` + Redis `PING`; logs exception class name only. |
| Dev launcher | `scripts/dev.ps1` | Loads `.env`, guards ports/Redis config, starts compose + API + web (`pnpm.cmd`), cleans up started processes on failure. |
| Dev stopper | `scripts/stop.ps1` | Stops only MediFlow-owned API/web process trees on 8000/3000; never local Redis or MySQL 8.0. |
| Worker stub | `apps/api/src/mediflow/worker.py` | Celery app (broker/backend from env). |
| API tests | `apps/api/tests/integration/test_health.py` | Real health endpoint test (ok + degraded). |
| Web app | `apps/web/src/app/page.tsx` | Health status page (loading/ok/degraded/error). |
| Web test | `apps/web/tests/page.test.tsx` | Vitest + Testing Library page test. |
| Compose | `docker-compose.yml` | MySQL/Redis/SeaweedFS/ClamAV with health checks. |
| MySQL init | `infra/mysql/init/01-init.sh` | Creates DBs/users; passwords from env. |

## Commands
- start everything: `powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1` (loads `.env`, guards ports 8000/3000 and `REDIS_URL`, starts compose + API + web)
- start infra only: `docker compose --env-file .env up -d`
- api deps: `cd apps/api; $env:UV_PYTHON_PREFERENCE = "only-system"; uv sync --dev` (system Python 3.14.11, not uv-managed)
- api dev: `cd apps/api; uv run --no-sync python -m uvicorn mediflow.main:app --reload --host 127.0.0.1 --port 8000` (local App Control blocks `uvicorn.exe`; use `python -m`)
- worker: `cd apps/api; uv run --no-sync python -m celery -A mediflow.worker.celery_app worker --pool=solo --loglevel=INFO`
- scheduler: `cd apps/api; uv run --no-sync python -m celery -A mediflow.worker.celery_app beat --loglevel=INFO`
- web deps: `cd apps/web; pnpm install`
- web dev: `cd apps/web; pnpm dev`
- api test: `cd apps/api; uv run --no-sync python -m pytest -q`
- api lint: `cd apps/api; uv run --no-sync ruff check .`
- api types (local; blocked on this machine by Windows Application Control): `cd apps/api; uv run --no-sync mypy`
- api types (verified in Docker): `cd D:\mediflow; docker run --rm -v "${PWD}:/work" -w /work/apps/api python:3.14.11-slim sh -lc "pip install --quiet uv==0.14.0 && UV_PROJECT_ENVIRONMENT=/tmp/api-venv uv sync --dev --python python3 --python-preference only-system --frozen && /tmp/api-venv/bin/python -m mypy"`
- web lint: `cd apps/web; pnpm lint`
- web typecheck: `cd apps/web; pnpm typecheck`
- web test: `cd apps/web; pnpm test`

## Known issues and blockers
| Severity | Issue | Phase |
|---|---|---|
| Medium | uv-managed Python 3.14.11 is blocked by Windows Application Control on this machine (`os error 4551`); use system Python 3.14.11 with `UV_PYTHON_PREFERENCE=only-system`. | P0.1 |
| Medium | Local `mypy` and `uvicorn.exe`/`console_scripts` are blocked by Windows Application Control; use `python -m uvicorn` and mypy in Docker (`python:3.14.11-slim`, `UV_PROJECT_ENVIRONMENT=/tmp/api-venv`). | P0.1 |
| Low | ESLint 10 peer warnings from `eslint-config-next@16.5.3` plugins (declare support up to eslint 9) but `pnpm lint` runs clean; kept per instruction. | P0.1 |

## Last session
- Done: Fixed `scripts/dev.ps1` (`pnpm.cmd`, process cleanup on failure/exit, 10s health timeouts); health check logs exception class name only with test that no secrets/tracebacks leak; `.gitignore` ignores `celerybeat-schedule*`, staged celerybeat files removed; README simplified to single-command start/stop. P0.1 gate fix only, no P0.2 work.
- Verified how: `stop.ps1` then `dev.ps1` ready; `http://localhost:3000/api/v1/health` `200 {"status":"ok","mysql":"ok","redis":"ok"}`; headless Chrome `Overall status OK`, `MySQL OK`, `Redis OK`; `stop.ps1` then ports 8000/3000 free. Forced-failure test (fake `pnpm.cmd` exiting 1) confirmed cleanup with exit 1 and no leftover processes. API tests `3 passed`, `ruff check .` passed, `ruff format --check .` 11 files formatted, Docker mypy `Success: no issues found in 11 source files`, `pnpm lint`/`typecheck` exit 0, `pnpm test` 2 passed, `compose ps` all 4 healthy (API tests require `.env` loaded into the shell first, per README).
- Left unfinished: User review of P0.1 gate (phase unchecked); local `mypy` and `uvicorn.exe` blocked by Windows App Control (Docker mypy / `python -m uvicorn` documented).
