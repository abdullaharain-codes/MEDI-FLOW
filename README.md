# MediFlow

MediFlow is a modular monolith for clinic operations (scheduling, billing, clinical, lab, pharmacy). This repository is in **P0.1 Setup**.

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

### 2) Start local infrastructure (Docker Compose)
Docker Compose runs **MySQL 8.4**, **Redis**, **SeaweedFS (S3)**, and **ClamAV**.
MySQL is published on `127.0.0.1:3307` and Redis on `127.0.0.1:6380` (local MySQL 8.0 on 3306 and local Redis on 6379 are not used). Set `REDIS_URL=redis://:<REDIS_PASSWORD>@127.0.0.1:6380/0` in `.env`.

```powershell
docker compose --env-file .env up -d
docker compose ps
```

### 3) Install API dependencies (uv)
Use the system Python 3.14.11 (do not use uv-managed Python).

```powershell
cd apps/api
$env:UV_PYTHON_PREFERENCE = "only-system"
uv sync --dev
```

### 4) Install web dependencies (pnpm)
```powershell
cd ../web
pnpm install
```

### 5) Run the API (host, hot reload)
Open a new PowerShell window:

```powershell
cd D:\mediflow
Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*#' -or $_ -match '^\s*$') { return }
  $name, $value = $_ -split '=', 2
  [Environment]::SetEnvironmentVariable($name, $value, 'Process')
}
cd apps/api
$env:UV_PYTHON_PREFERENCE = "only-system"
uv run --no-sync python -m uvicorn mediflow.main:app --reload --host 127.0.0.1 --port 8000
```

Health endpoint: `http://127.0.0.1:8000/api/v1/health`

### 6) Run the web app (host, hot reload)
Open a new PowerShell window:

```powershell
cd D:\mediflow
Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*#' -or $_ -match '^\s*$') { return }
  $name, $value = $_ -split '=', 2
  [Environment]::SetEnvironmentVariable($name, $value, 'Process')
}
cd apps/web
pnpm dev
```

Web page: `http://localhost:3000` (shows API/MySQL/Redis health via Next.js `/api` rewrite)

### 7) Run Celery worker/scheduler (host, Windows)
Open new PowerShell windows and load `.env` the same way as above, then:

```powershell
cd D:\mediflow\apps\api
$env:UV_PYTHON_PREFERENCE = "only-system"
uv run --no-sync python -m celery -A mediflow.worker.celery_app worker --pool=solo --loglevel=INFO
```

```powershell
cd D:\mediflow\apps\api
$env:UV_PYTHON_PREFERENCE = "only-system"
uv run --no-sync python -m celery -A mediflow.worker.celery_app beat --loglevel=INFO
```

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
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync python -m pytest -q
uv run --no-sync mypy
```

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

## Notes
- P0.1 only includes setup + health check. No authentication, domain models, or business features.
- `reference-design/` is visual reference only. Never import it. It is excluded from Docker builds and must be deleted before deployment.
- The SRS source file in this repo is `MediFlow-SRS.md`.
