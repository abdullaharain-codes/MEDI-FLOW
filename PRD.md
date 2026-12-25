# MediFlow: Product Requirements Document

Status: Draft for approval. Date: 23 Dec 2026.
Source of truth: **MediFlow Final SRS v5.0**. If this file disagrees with it, the SRS wins, except for approved change requests (`requirements.md`, section 1).

## 1. Problem

A healthcare organization runs outpatient branches in several Pakistani cities. It needs booking, visits, lab, pharmacy and money in one system. The SRS sets the goals; the problems behind them are:

| Problem | What goes wrong |
|---|---|
| Separate booking records | Double-booked slots, lost appointments |
| One patient, many branch files | History is missing at the point of care |
| Untraceable cash and transfer screenshots | Leakage, fraud, disputes |
| Editable records | Clinical or financial history changes silently |
| No branch view | Managers cannot see appointments, money or stock |

## 2. Target users

| User | Main need |
|---|---|
| Patient or guardian | Book from a phone, know the fee and rules, see own records |
| Receptionist | Find or register a patient and book in under 2 minutes |
| Cashier | Record every rupee against an invoice and shift; check proofs |
| Doctor | See the queue and history, record the visit, prescribe, order tests |
| Nurse | Record vitals quickly |
| Lab technician and verifier | Track samples, enter and verify results |
| Branch, city and organization managers | Approve exceptions, see performance |
| Medical Director | Review clinical access and critical results |
| Pharmacist (after MVP) | Dispense safely, keep stock correct |

## 3. Goals

1. A slot is never double-booked.
2. One patient record works at every branch.
3. Every rupee traces to a cashier, shift and invoice.
4. Clinical and financial history cannot be silently changed.
5. Managers see each branch's appointments and money (stock arrives with R3).

## 4. MVP scope: releases R0, R1 and R2

| Release | Includes | Usable result |
|---|---|---|
| R0 Foundation | Setup, CI, staff sign-in with MFA, roles and scopes, branches, audit, files, backups | Secure base |
| R1 Front desk and money | Public site, patients and portal, scheduling, queue, invoices, payments, proofs, refunds, shifts, messages, daily reports | A branch can book and collect |
| R2 Clinical and lab | Encounters, vitals, diagnoses, allergies, medicine catalog, prescriptions, laboratory | A branch can treat and test |

**After MVP:** R3 pharmacy (suppliers, stock, dispensing, sales, transfers) and R4 management (dashboards, full export, tuning). The MVP prints prescriptions but does not track medicine stock.

## 5. Core features

| # | Feature | Release | SRS |
|---|---|---|---|
| F1 | Staff and patient sign-in, permissions scoped to organization, city or branch | R0, R1 | IAM |
| F2 | Organization, branches, services, prices, policy settings | R0, R1 | ORG |
| F3 | Public website with doctors, availability and online booking | R1 | WEB |
| F4 | Patient registry with MRN, duplicate warning, merge, family links | R1 | PAT |
| F5 | Sessions, fixed slots, walk-ins, check-in, queue and token display | R1 | SCH |
| F6 | Invoices, payments, transfer proofs, refunds, cashier shifts | R1 | BIL |
| F7 | Encounters, signed notes, access rule, break-glass | R2 | CLI |
| F8 | Prescriptions with allergy, duplicate and interaction warnings | R2 | RX |
| F9 | Lab orders, sample tracking, two-person verification, reports | R2 | LAB |
| F10 | SMS, email and in-app notifications | R0 to R2 | NTF |
| F11 | Reports and audit | R0 to R2 | RPT, AUD |

## 6. Main flow

```
Book (online or desk) -> Invoice created -> Pay at branch, or upload proof
 -> Check-in (fee collected) -> Token and queue -> Nurse records vitals (R2)
 -> Doctor consults -> Signs note (R2) or clicks Complete (R1)
 -> Prescription and lab orders (R2) -> Pay for lab -> Sample -> Result
 -> Different person verifies -> Report released to portal
```

## 7. User stories

| ID | As a... | I want to... | So that... | Rel |
|---|---|---|---|---|
| US-01 | staff member | sign in with password and authenticator code | my account is protected | R0 |
| US-02 | owner | give people roles for one branch, city or the organization | they see only their area | R0 |
| US-03 | patient | book a slot with an OTP and no password | booking is quick | R1 |
| US-04 | patient | see the fee and cancellation rules before confirming | there are no surprises | R1 |
| US-05 | patient | upload a transfer proof | I can pay before visiting | R1 |
| US-06 | patient | reschedule or cancel within policy | I do not need to call | R1 |
| US-07 | receptionist | search before registering | duplicates are avoided | R1 |
| US-08 | receptionist | check patients in and give tokens | the queue stays fair | R1 |
| US-09 | cashier | claim, accept or reject proofs | two cashiers never process one proof | R1 |
| US-10 | cashier | close my shift with a count | differences are visible | R1 |
| US-11 | branch manager | approve refunds and discounts within my limit | money exceptions are controlled | R1 |
| US-12 | nurse | record vitals for checked-in patients | the doctor has them ready | R2 |
| US-13 | doctor | see history from all branches for my patients | care is continuous | R2 |
| US-14 | doctor | open a record in an emergency with a reason | care is not blocked | R2 |
| US-15 | doctor | be warned about allergies and interactions | prescribing is safer | R2 |
| US-16 | lab verifier | release only results someone else entered | errors are caught | R2 |
| US-17 | patient | read released reports and prescriptions | I keep my records | R2 |

## 8. Success metrics

This is a portfolio build with invented data, so these are engineering and usability targets, not business results.

| Metric | Target | How measured |
|---|---|---|
| Double bookings | 0 in 100 simultaneous attempts on one slot | AC-01 test |
| Money reconciliation | Differences of 0 rupees between ledger, invoices, shifts and reports | AC-06, AC-16 |
| Cross-branch or cross-patient leaks | 0 | Authorization test matrix (AC-02) |
| Receptionist registers and books | Under 2 minutes | Timed walkthrough (NFR-08) |
| Signed-in patient books | Under 90 seconds | Timed walkthrough (NFR-08) |
| API speed at 50 requests/s, peak 150 | Reads 300 ms, writes 800 ms at 95th percentile | Load test (NFR-01) |
| Open high-risk security findings at release | 0 | ASVS review |

## 9. Assumptions

- One organization, one database, PKR, Asia/Karachi, English only.
- Up to 10 branches at launch; designed for 25 branches, 300 concurrent users, 500,000 patients.
- Branches have internet and printers. No offline mode.
- Policy values (fees, limits, percentages) are editable settings.
- Demo environments use invented data and send no real messages.

## 10. Risks

| Risk | Impact | Response |
|---|---|---|
| Scope is large for a small team | MVP never finishes | Release gates; R1 first; change requests only |
| Permission or branch-scope mistake | Patient data exposed | One authorization service; automated matrix tests |
| Concurrency bugs in slots or money | Double booking or double posting | Database constraints, locks, idempotency, concurrency tests |
| Coding AI reports work as done when it is not | Hidden defects | Review changed files and test output for every phase |
| Payment proof fraud | Lost money | Cashier checks the bank statement; unique reference; audit |
| Prepayment bypass through BR-14 | Unpaid confirmed slots | Open change request CR-02 |
| Wrong clinical master data | Unsafe warnings or ranges | Named clinical approver, versioned lists |
| Tax and privacy rules unconfirmed | Cannot go live | Fiscal adapter; legal go-live gates (SRS 15.3) |

## 11. Out of scope

Inpatient care, wards, theatre, telemedicine, native mobile apps, radiology image storage, insurance and corporate billing, online payment gateway, AI features, FHIR API, multi-organization SaaS, offline mode. Urdu and WhatsApp are later candidates. Nothing here is built "just in case".

## 12. MVP acceptance criteria

The MVP is accepted when:

1. SRS criteria AC-01 to AC-11 and AC-14 to AC-16 (for R0 to R2) pass. AC-12 and AC-13 belong to R3.
2. The R1 and R2 main flows pass end to end on staging with each real role.
3. AC-17 (performance, restore time, recovery point) passes before any pilot.
4. No critical or high-severity issue is open.
5. The product owner signs off each release.

Real patients additionally require the SRS 15.3 go-live checklist.
