# MediFlow: Rules for the Coding AI

These rules are mandatory. If a rule blocks a task, stop and say why.

## 1. Before any work

1. Read this file, then `memory.md`, then only the sections of the other documents that the task needs.
2. Authority: SRS v5.0 (with approved change requests) > `requirements.md` > `architecture.md` > `design.md` > `phases.md`.
3. State your plan and the files you will touch.
4. Work on **one phase** only.

## 2. Do

- Keep changes small and focused.
- Write tests with the code, including failure and permission cases.
- Reuse the shared building blocks (`architecture.md` section 4) before writing new code.
- Put business rules in services and policies, never in routers or React components.
- Say "not done" or "not tested" when that is true.
- Ask when a choice affects money, clinical data, permissions or the requirements.

## 3. Do not

- Invent features, fields, roles, statuses or screens, or change requirements silently.
- Build out-of-scope items (SRS section 1), even "just in case".
- Skip, delete or weaken a test or check to make it pass.
- Edit the SRS or the planning documents. Only `memory.md` is yours to update.
- Edit a migration that is already merged; add a new one.
- Commit, push, force-push or deploy without being asked.
- Add a dependency without asking (give the reason, licence and maintenance status).
- Use real patient data.
- Leave `TODO`, mock or placeholder behaviour without listing it in your report.

## 4. Libraries

**Approved:** the stack in `architecture.md` section 2.

| Avoid | Use instead |
|---|---|
| JWT sessions, tokens in localStorage | Server sessions in secure cookies |
| `float` for money | `Decimal` and `DECIMAL`; strings in JSON |
| Naive datetimes, `datetime.utcnow()` | Timezone-aware UTC through `Clock` |
| Raw SQL built from strings | SQLAlchemy with bound parameters |
| `create_all()` outside tests | Alembic |
| SQLite in integration tests | Real MySQL |
| MinIO | SeaweedFS locally, S3 in cloud |
| Redux | TanStack Query and local state |
| moment.js | `Intl` and date-fns |
| Microservices, Kafka, Kubernetes, GraphQL | The modular monolith |
| AI or third-party analytics services | Not in scope |

## 5. Code standards

- Python: type hints everywhere, mypy clean, Ruff. TypeScript: `strict`, no `any`, no `@ts-ignore` without a written reason.
- Clear names; small functions; comments explain why.
- **OOP with purpose:** classes for services, repositories, adapters and state machines. Plain functions for pure rules. Composition over deep inheritance. Remove real duplication; do not build abstractions for cases that do not exist yet.
- Each module writes only its own tables.
- Never trust client values for price, total, role, branch or status.

## 6. Error handling

- Raise typed domain errors (`SlotTaken`, `ShiftNotOpen`); one handler maps them to the SRS 11.2 format.
- Never return stack traces or SQL to users.
- No empty `except`. No catch that hides a failure.
- A failed business action rolls back completely.
- External calls have timeouts and retries, and run outside transactions.
- Screens show a helpful message and keep the user's input.

## 7. Security and patient data

- Every new endpoint declares its permission and scope check, with tests for wrong role, branch and patient.
- No patient data or secrets in logs, URLs, error reports, fixtures or commit messages.
- Scan uploads before anyone can open them.
- Audit sign-ins, changes, clinical reads, exports, prints, approvals, permission changes.

## 8. Secrets

- All local secrets go in `.env`. Code reads them from environment variables only, with no real default values.
- `.env.example` lists every variable name with a fake value.
- Staging and production use a secret manager (SEC-09), not a committed or copied `.env`.
- Minimum `.gitignore`:

```
.env
.env.*
!.env.example
*.pem
*.key
*.p12
secrets/
backups/
*.sql.gz
.next/
node_modules/
__pycache__/
.venv/
coverage/
```

- If a secret is ever committed: stop, report it, and replace the secret. Deleting the file is not enough.

## 9. `reference-design/`

- **Read and look only.**
- Never import, call, copy code, classes or assets from it, or reference its paths in the app.
- Rebuild screens with our own components and tokens from `design.md`.
- It is excluded from build, lint, tests and Docker, and deleted before production.
- CI fails if any source file under `apps/` mentions `reference-design`.

## 10. Testing and CI

- Every change: lint, types, unit, integration, authorization; concurrency tests when slots, money or stock change.
- End of every phase: the **whole** suite in CI plus end-to-end tests for that phase.
- CI also runs secret, dependency and container scans.
- A feature "works" only when you ran it and show the output.

## 11. Report format (end of every task)

1. What was done, with SRS IDs.
2. Files added, changed, removed.
3. Commands run and their real results.
4. Not done, not tested, known issues.
5. Assumptions and questions.
6. Suggested next step (do not start it).

## 12. Stop and ask when

- Documents conflict or a requirement is missing.
- A migration could lose data.
- A test can only pass by weakening a rule.
- The task needs a new dependency, service or cost.
- The same fix has failed twice.

## 13. `memory.md`

Create it in P0.1. Read it at the start of every chat; update it at the end of every task. Keep it under about 200 lines; summarise old entries. **No secrets or patient data.**

```markdown
# MediFlow Memory

## Now
Release / phase:
Status: not started | in progress | in review | passed
Next action:

## Tracker
- [ ] P0.1 Setup
- [ ] P0.2 CI and core
- [ ] P0.3 Staff identity
- [ ] P0.4 Permissions
- [ ] P0.5 Audit
- [ ] P0.6 Organization
- [ ] P0.7 Files and operations
(add R1 and R2 phases from phases.md)

## Decisions
| Date | Decision | Why |

## Map of the code
| Area | Path | Notes |

## Commands
start / test / migrate / lint:

## Known issues and blockers
| Severity | Issue | Phase |

## Last session
Done, verified how, left unfinished:
```

Tick a phase only after its gate passes review, not when the code is written. If `memory.md` disagrees with the code, trust the code and fix `memory.md`.
