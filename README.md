# MediFlow

MediFlow is a modular monolith for clinic operations (scheduling, billing, clinical, lab, pharmacy). This repository is in **P0.2 CI and core**.

## Local setup (Windows / PowerShell)

### Prerequisites
- Node.js 24 LTS (this repo is developed with Node 24; do not use Node 26)
- pnpm 12
- uv
- System Python 3.14.11 (official installer; used via uv with `UV_PYTHON_PREFERENCE=only-system`, not uv-managed Python)
- Docker Desktop (Docker Engine + Compose)

### 1) Create local environment file
Create `.env` yourself from `.env.example` and replace every `change-me-*` value.  
Do not commit `.env`. Use alphanumeric passwords (letters, digits, `_`, `-`) for MySQL passwords.

```powershell
Copy-Item .env.example .env
# Edit .env with real local values before starting services.
```

### 2) Start everything with one command
Docker Compose runs **MySQL 8.4**, **Redis**, **SeaweedFS (S3)**, and **ClamAV**.
MySQL is published on `127.0.0.1:3307` and Redis on `127.0.0.1:6380` (local MySQL 8.0 on 3306 and local Redis on 6379 are not used).
Set `REDIS_URL=redis://:<REDIS_PASSWORD>@127.0.0.1:6380/0` in `.env` (the password must equal `REDIS_PASSWORD`).

`scripts/dev.ps1` loads `.env`, checks that ports 8000 and 3000 are free and `REDIS_URL` agrees with `REDIS_PASSWORD`, starts the containers, then starts the API and web app with hot reload:

```powershell
cd D:\mediflow
powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1
```

If your PowerShell execution policy allows local scripts, `.\scripts\dev.ps1` also works.

- API health endpoint: `http://127.0.0.1:8000/api/v1/health`
- Web health page: `http://localhost:3000` (uses Next.js `/api` rewrite to the API)
- Dev logs and process IDs are printed by the script (logs live under `$env:TEMP\mediflow-dev`).
- To stop only the MediFlow API and web dev servers (never local Redis or MySQL 8.0):
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\scripts\stop.ps1
  ```
- To stop the containers as well, then run `docker compose --env-file .env down`.

## Tests and checks

### API
```powershell
cd D:\mediflow
Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*#' -or $_ -match '^\s*$') { return }
  $name, $value = $_ -split '=', 2
  [Environment]::SetEnvironmentVariable($name, $value, 'Process')
}
cd apps/api
$env:UV_PYTHON_PREFERENCE = "only-system"
uv sync --frozen --dev
uv run --no-sync alembic upgrade head
uv run --no-sync python -m mediflow.core.grants
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy
uv run --no-sync pytest -m unit
uv run --no-sync pytest -m integration
```

All API commands use `uv run` (Python 3.14.11 via system Python with `UV_PYTHON_PREFERENCE=only-system` on Windows). `pytest -m integration` runs only against `mediflow_test` and applies grants there; the grants CLI without arguments targets `mediflow`.

If `mypy` is blocked by local Windows Application Control policy, run it in Docker (uses an isolated `/tmp/api-venv` so the Windows `.venv` is untouched):

```powershell
cd D:\mediflow
docker run --rm -v "${PWD}:/work" -w /work/apps/api python:3.14.11-slim sh -lc "pip install --quiet uv==0.14.0 && UV_PROJECT_ENVIRONMENT=/tmp/api-venv uv sync --dev --python python3 --python-preference only-system --frozen && /tmp/api-venv/bin/python -m mypy"
```

### Web
```powershell
cd D:\mediflow\apps\web
pnpm lint
pnpm typecheck
pnpm test
```

## CI
`.github/workflows/ci.yml` runs on `push` and `pull_request` with `permissions: contents: read` and all actions pinned by full commit SHA:
- `api`: uv 0.14.0, Python 3.14.11, `cp .env.example .env`, `docker compose up -d --wait mysql redis`, `uv sync --frozen --dev`, Alembic upgrade, grants CLI, ruff, mypy, `pytest -m unit`, `pytest -m integration` (all via `uv run`).
- `web`: Node 24.18.0, pnpm 12.30.1, `pnpm install --frozen-lockfile`, lint, typecheck, test, build.
- `security`: full-history gitleaks 8.30.1 (image pinned by digest), `pip-audit==2.10.1`, `pnpm audit --audit-level=high`, Trivy 0.77.0 (`vuln,secret,misconfig`), and guards against tracked secrets or `reference-design` mentions under `apps/`.
- `sbom`: CycloneDX API SBOM (`uv export --frozen --format cyclonedx1.5`) and CycloneDX web SBOM (Trivy), uploaded as the `sbom` artifact.

## Notes
- P0.2 includes CI plus core errors, structured logging, DB base, grants, and test harness. No authentication, domain models, or business features yet.
- `reference-design/` is visual reference only. Never import it. It is excluded from Docker builds and must be deleted before deployment.
- The SRS source file in this repo is `MediFlow-SRS.md`.
