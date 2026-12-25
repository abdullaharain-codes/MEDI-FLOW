# MediFlow: Development Plan

Build one small phase at a time. A phase starts only when the one before it passes its gate.

## 1. How each phase runs

1. The lead gives the coding AI a prompt for **one** phase.
2. The AI states its plan and files, then implements with tests.
3. The AI reports changed files and real command output.
4. You paste that into the review chat. The lead reviews and writes corrections.
5. Gate passes -> update `memory.md` -> next phase.

**Order inside a phase:** migration -> models and rules -> service -> API and authorization -> tests -> UI -> end-to-end test -> docs.

## 2. Definition of Done

**Every phase**
- Acceptance points below pass as automated tests.
- Lint, format, type check, unit, integration and authorization tests pass locally **and in CI**.
- All earlier tests still pass.
- Migration applies to an empty and to a seeded database.
- UI has loading, empty, error and success states and works at 360 px.
- No secrets or patient data in code or logs.
- No open critical or high issue.
- `memory.md` and API docs updated.

**Every release, additionally:** end-to-end tests of main flows, user acceptance on staging by role, review of the migration on a copy, audit and alerts in place, product owner sign-off.

## 3. Design track (before frontend work)

| Step | Output | Before |
|---|---|---|
| UI-0 | Stitch base style and S-01 to S-04 | P0.3 |
| UI-1 | R1 screens, tested as a clickable prototype | P1.1 |
| UI-2 | R2 screens | P2.1 |

## 4. R0: Foundation

| Phase | Work | Needs | Must prove |
|---|---|---|---|
| P0.1 Setup | Repo, folders, pinned versions, Compose (MySQL, Redis, SeaweedFS, ClamAV), `.env.example`, `.gitignore`, health check | none | One command starts everything; no secrets in Git |
| P0.2 CI and core | GitHub Actions, scans, config, errors, request ID, logging, DB base, test harness | P0.1 | A broken test or committed secret fails CI |
| P0.3 Staff identity | Invite, password, TOTP, recovery, lockout, sessions, CSRF, reset; email adapter and outbox | P0.2 | IAM-01, 02, 04, 05, 06, 09 |
| P0.4 Permissions | Roles, scopes, `Authorizer`, route inventory, matrix test harness, active branch | P0.3 | IAM-07, 08; MFA reset by a higher role (rest of IAM-06); AZ-01 to AZ-06 |
| P0.5 Audit | Append-only events, DB grants, hash checkpoint; add logging to P0.3 and P0.4 actions | P0.4 | AUD-01, AUD-02; AC-15 |
| P0.6 Organization | Organization, cities, branches, departments, rooms, states | P0.5 | ORG-01, ORG-02 (checks for appointments, shifts, stock are added as those tables arrive) |
| P0.7 Files and operations | Upload, scan, signed links, rate limits, backup and restore scripts, staging, threat model | P0.5 | AC-14; restore drill recorded |

**Milestone M0:** secure base; AC-02 (so far), AC-14, AC-15 pass.

## 5. R1: Front desk and money

| Phase | Work | Needs | Must prove |
|---|---|---|---|
| P1.1 Catalog and settings | Services, prices, hours, holidays, tax, accounts, policy values | M0 | ORG-03, 04; BR-09 |
| P1.2 Doctors and sessions | Profiles, templates, sessions, leave, slot generation | P1.1 | ORG-05, SCH-01, 02; BR-02, 04 |
| P1.3 Patients | Registry, search, duplicates, merge, consent | M0 | PAT-01 to 04, 06; AC-08; NFR-02 on seeded data |
| P1.4 Billing core | Charges, numbering, invoices, money rules, fiscal fields and disabled adapter | P1.1, P1.3 | BIL-01, 02, 09; numbering concurrency |
| P1.5 Booking | Holds, slot claims, desk and walk-in booking with invoice, state machine | P1.2, P1.4 | SCH-03, 04; BR-01 to 08; **AC-01** |
| P1.6 Shifts and payments | Shifts, payments, allocations, credit, idempotency, receipts | P1.4 | BIL-03, 04, 06, 08, 10; BR-18 |
| P1.7 Check-in and queue | Check-in, tokens, queue, display, delay, doctor actions with CR-01, no-show job | P1.5, P1.6 | SCH-06, 07; BR-10, 19 |
| P1.8 Proofs | Upload, worklist, decisions, timers. **Decide CR-02 first** | P1.6, P0.7 | BIL-05; BR-11 to 17; **AC-03, AC-04** |
| P1.9 Changes and refunds | Cancel, reschedule, approvals, credit notes, refunds, reversals, bulk session cancel | P1.7, P1.8 | BIL-07, SCH-05; **AC-05, AC-06, AC-07** |
| P1.10 Website and portal | Public pages, patient OTP, online booking, family links, portal | P1.9 | IAM-03, 10; WEB-01, 02, 04, 05; PAT-05, 08; NFR-08 |
| P1.11 Messages, reports, import | Templates, reminders, daily sheet, balances, exports, audit search, imports | P1.9 | NTF-01 to 03; RPT-01, 02, 06; AUD-03; ADM-01; AC-16 |

**Milestone M1:** a branch can book and collect.

## 6. R2: Clinical and laboratory

| Phase | Work | Needs | Must prove |
|---|---|---|---|
| P2.1 Clinical access | Access rule, restricted, break-glass, read auditing | M1 | CLI-06 (built **before** any clinical data) |
| P2.2 Encounters | Vitals, notes, autosave, sign, amend; remove CR-01 button | P2.1 | CLI-01 to 05; **AC-09** |
| P2.3 Diagnoses and history | ICD-11, problems, allergies, timeline, attachments, prints | P2.2 | CLI-04, 07, 08, 09 |
| P2.4 Prescriptions | Catalog, interactions, warnings, print | P2.3 | RX-01 to 04; **AC-10** |
| P2.5 Lab catalog and orders | Tests, ranges, orders, payment gate | P2.2 | LAB-01, 02; WEB-03 |
| P2.6 Samples | Labels, custody, manifests | P2.5 | LAB-03, 04 |
| P2.7 Results and reports | Entry, verification, critical alerts, PDF | P2.6 | LAB-05 to 07; **AC-11** |
| P2.8 Records and close-out | Portal records, data requests, lab report, hardening | P2.4, P2.7 | PAT-07, 09; RPT-03 |

**Milestone M2 (MVP):** then load test, security review, restore drill, full regression. AC-17 passes.

## 7. After MVP

- **R3 Pharmacy:** suppliers and receipts -> ledger -> dispensing and sales -> returns and adjustments -> transfers -> alerts and register. AC-12, AC-13.
- **R4 Management:** dashboards, full export with second approval, tuning.

Each gets detailed phases when the previous release passes.

## 8. Priorities

1. Security and data integrity.
2. Correct money and slot behaviour.
3. Complete main flows.
4. Speed and polish. Items marked (S) come last.

## 9. Testing checkpoints

| Level | When |
|---|---|
| Unit, integration (real MySQL and Redis), authorization | Every change |
| Concurrency (slots, payments, numbering) | Every change to those areas |
| End to end | End of each phase with UI; every release |
| Load, security, restore | Before pilot and major releases |

## 10. First prompt for the coding AI (P0.1)

Use this after you approve the documents.

```
You are implementing MediFlow. Read rules.md, architecture.md and phases.md first.
Do phase P0.1 (Setup) ONLY.

Before writing files, list the files you will create and the exact versions you
will pin, checking each is a currently supported release. Wait for my OK.

Then:
1. Create the folder structure in architecture.md section 3 (only what P0.1 needs).
2. apps/api: uv project, FastAPI app factory, GET /api/v1/health that checks
   MySQL and Redis, settings loaded from environment variables with validation.
3. apps/web: Next.js, TypeScript strict, Tailwind, one placeholder page.
4. docker-compose.yml: proxy, web, api, worker, scheduler, MySQL 8.4, Redis,
   SeaweedFS, ClamAV, with health checks.
5. .env.example (names and safe placeholders only), .gitignore, .dockerignore
   (exclude reference-design/), AGENTS.md, and reference-design/README.md
   saying "Visual reference only. Never import. Delete before deployment."
6. One real test for api and one for web.
7. Create memory.md from the template in rules.md.

Do not add authentication, models or features. Do not commit real secrets.

When finished, report: files changed, exact commands run with their output,
anything not working, and assumptions made. Do not claim success for anything
you did not run.
```
