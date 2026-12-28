# MediFlow: Requirements Companion (testable requirements)

This file **does not replace** MediFlow Final SRS v5.0. The SRS holds the requirement text, permission matrix (section 3), business rules (4), status models (6) and table list (10). This file adds how each MVP requirement is **tested**, its edge cases, and the approved or open changes. Requirement IDs match the SRS.

## 1. Change requests

| ID | Change | Status |
|---|---|---|
| CR-01 | **R1 visit completion.** The assigned doctor may move an appointment `In Consultation -> Completed` with a "Complete visit" action. In R2, signing the note performs this transition and the manual action is removed. Audited. Visits completed in R1 have no encounter. | **Approved** 23 Dec 2026 |
| CR-02 | **BR-14 and prepayment.** Do not auto-confirm an unreviewed proof when prepayment is required (BR-07 or service setting). Keep it `Pending Review` and alert the cashier and Branch Manager. Also needs a rule for what happens at slot time. | **Open.** SRS behaviour applies until approved. Decide before phase P1.8 |

## 2. Interpretations to confirm

The SRS does not fully define these. The stated default is used unless you change it.

| ID | Gap | Default | Needed by |
|---|---|---|---|
| Q-01 | MRN check digit method | Luhn over the 8 digits | P1.3 |
| Q-02 | "Working hours" in BR-13 | The branch's opening hours, excluding holidays | P1.8 |
| Q-03 | Rounding of halves | Half-up, for lines and for the rupee total | P1.4 |
| Q-04 | Late cancel of a **partly** paid booking | Keep the lower of the amount paid and 50% of the total; never chase the rest | P1.9 |
| Q-05 | How an automatic cancellation refund is approved | System creates the credit note and refund request; paying money out still needs the approval in SRS 3 | P1.9 |
| Q-06 | Doctor "treated in the last 30 days" | A completed appointment or signed note by that doctor in that period | P2.1 |
| Q-07 | "Appointment with that doctor today" | Today in Asia/Karachi; excludes Cancelled, Expired and No-show | P2.1 |
| Q-08 | Breached password check (IAM-01) | Pwned Passwords range API (only a hash prefix is sent). If it is down, the password is refused with 503 `SERVICE_UNAVAILABLE`; no local list. Decided 29 Dec 2026; revisit at final manual testing | P0.3 |

## 3. Roles, permissions and authorization

Roles, scopes and the action matrix are SRS section 3. Implementation rules:

| ID | Requirement | Test |
|---|---|---|
| AZ-01 | Code checks **permission codes** (for example `invoice.issue`), never role names. | Search code for role-name checks: none |
| AZ-02 | Every endpoint checks permission, branch scope and record ownership (SEC-05). An endpoint with no declared permission fails CI. | Route inventory test |
| AZ-03 | A record outside the caller's scope returns 404; a forbidden action on a visible record returns 403. | Matrix: each endpoint x wrong role, branch, patient |
| AZ-04 | Lists, searches, reports and exports filter by scope in the database query. | Seed two branches; count rows per user |
| AZ-05 | Requester can never approve; result enterer can never verify, even with both roles. | Same-user attempt fails in API and DB CHECK |
| AZ-06 | Role changes apply on the next request. | Revoke, then call again: denied |
| AZ-07 | Approval limits: refund, credit note, void, reversal: Branch Manager up to and including PKR 10,000, Owner above. Discount: up to and including 20%, Owner above. Write-off: Owner only. | Test 10,000.00 and 10,000.01; 20% and 20.01% |
| AZ-08 | Receptionists, cashiers, managers and Owner get no clinical fields in any response. | Response schema tests per role |

## 4. Authentication

| SRS ID | Passes when | Edge cases |
|---|---|---|
| IAM-01 | Invite link works once; password under 12 characters or breached is refused | Expired or reused link; duplicate staff email |
| IAM-02 | No staff session is usable until the TOTP code passes; 10 recovery codes shown once | Reused recovery code or TOTP code; clock drift of one step |
| IAM-03 | OTP expires at 5 minutes, dies after 3 wrong tries; 4th send within 15 minutes is refused | Parallel sends; SMS down (email offered); shared family mobile |
| IAM-04 | 5th failure locks for 15 minutes and alerts the user | Wrong MFA code also counts; message does not reveal if the account exists |
| IAM-05 | Staff screen locks after 15 idle minutes, session ends at 12 hours; patient 30 minutes and 7 days | Background polling must not count as activity; unsaved form data survives re-sign-in |
| IAM-06 | Reset link is single use; lost MFA is reset only by a higher role | Reset ends other sessions; nobody resets their own MFA this way |
| IAM-07 | Scoped assignments can be added and removed; audited | Cannot grant above own authority; last Owner cannot be removed |
| IAM-08 | Active branch is shown on every staff screen and checked by the server | Assignment removed while active |
| IAM-09 | Disabling ends all sessions at once | Request already open |
| IAM-10 (S) | User sees and ends own sessions | Ending the current session |

## 5. Functional requirements: R0 and R1

| SRS ID | Passes when | Edge cases |
|---|---|---|
| ORG-01 | Profile, cities, branches, departments, rooms can be managed | Duplicate branch code; stale version returns 409 |
| ORG-02 | Only listed branch transitions work; close is blocked with future appointments, open shifts or stock | Booking made while closing |
| ORG-03 | Price resolves branch, then city, then organization (BR-09) on the booking date | Overlapping ranges refused; no price means not bookable |
| ORG-04 | Hours, holidays, tax profile, invoice code, accounts, policy values editable | Policy change affects new bookings only |
| ORG-05 | Expired PMDC registration blocks new sessions | Expiry between booking and visit: flag to manager |
| WEB-01, 02 | Pages load without sign-in; only opted-in doctors appear | Opted-out doctor's direct URL returns 404 |
| WEB-04 | Flow in SRS 5.1 shows fee, rules and reference | Slot taken mid-flow; hold expired; OTP retry |
| WEB-05 | Text address always shown; map link optional | No map link configured |
| PAT-01 | Unique MRN; name, gender, DOB or age required | DOB in future or age over 120; age entered sets `dob_estimated` |
| PAT-02 | Search by MRN, mobile, CNIC, name plus age or gender within 500 ms (NFR-02) | Shared mobile returns several; merged record redirects |
| PAT-03 | Possible duplicate warns before save | Same name and DOB; user proceeds with a reason |
| PAT-04 | Merge then unmerge restores both histories (AC-08) | Self-merge, merge chain, records created after merge stay with the survivor on unmerge |
| PAT-05 | Claim code plus DOB links once; guardian access ends at 18 | Used or expired code; 29 February birthday; revoked link |
| PAT-06 | Consent stores text version, date, channel; marketing separate | New text version |
| PAT-08 | Portal shows own and linked records only | Guessed public ID of another patient returns 404 |
| SCH-01, 02 | Templates create dated sessions; leave and holidays flag bookings | Overlap or under 60 minute gap across branches refused (BR-04) |
| SCH-03 | BR-01 to BR-07 hold under concurrency (AC-01) | Two tabs; same patient, two doctors, same time; exactly 1 hour and 30 days ahead |
| SCH-04 | Only SRS section 6 transitions (plus CR-01) succeed | Third reschedule refused; reschedule under 4 hours refused; No-show correction same day only |
| SCH-05 | Bulk cancel or move notifies each patient and creates refund worklist | Job retried: no duplicate notices or refunds |
| SCH-06 | Queue updates within 10 seconds; token display has no names | Patient over 15 minutes late moves behind those waiting |
| SCH-07 | Check-in, called, start, end recorded | Call next with empty queue |
| BIL-01, 02 | One charge per source; invoice number per branch and year, never reused | 100 parallel issues: no duplicate or reused number; year change at midnight Karachi time |
| BIL-03 | Cash, transfer, wallet, card-terminal recorded; no card data | No open shift: `SHIFT_NOT_OPEN`; zero or negative amount |
| BIL-04 | Split and part payments; excess becomes credit | Allocation above balance refused |
| BIL-05 | Claim, accept, reject, resubmit; claim released after 15 idle minutes | Double accept makes one payment (AC-04); duplicate reference 409; identical file warns |
| BIL-06 | 80 mm receipt and A4 invoice; reprint says "Duplicate" | Long names; Urdu script in names |
| BIL-07 | Requests need the correct approver | Void with money paid refused; refund above paid refused |
| BIL-08 | One open shift per cashier; variance over PKR 500 needs sign-off | Exactly 500 needs none; payment while closing refused |
| BIL-09 | Adapter fields and retry queue exist; disabled by default | Enabled with provider down: receipt marked pending |
| BIL-10 | Same Idempotency-Key returns the same result; same key with different body is refused | Timeout then retry; two parallel identical requests |
| RPT-01, 02, 06 | Totals equal ledger (AC-16); CSV, XLSX, PDF scoped and audited | Text starting with `=`, `+`, `-`, `@` is neutralised in exports |
| AUD-01 to 03 | Listed actions logged; app cannot update or delete entries; tampering detected (AC-15) | Edit a row directly in a test DB: daily check fails |
| ADM-01 | Dry run reports row errors and writes nothing | Re-running the same import creates no duplicates |

## 6. Functional requirements: R2

| SRS ID | Passes when | Edge cases |
|---|---|---|
| PAT-07 | Data requests tracked with 30 day due date | Overdue flag |
| PAT-09 | Portal shows released reports, issued prescriptions, diagnosis and advice; no working notes | Held "review first" report appears after review or 72 hours |
| WEB-03 | Tests show branch price and preparation | No branch price |
| CLI-01 | Encounter opens only from a checked-in appointment, once | Two tabs |
| CLI-02 | Vitals have units; impossible values rejected, unusual values warned | Celsius versus Fahrenheit |
| CLI-03 | Drafts autosave | Session lock, network drop, two devices (stale version 409) |
| CLI-04 | ICD-11 or free text; "no known allergies" distinct from "not asked" | NKA then an allergy is added |
| CLI-05 | Signed note is immutable; amendment makes a new version with reason (AC-09) | Direct update attempt fails |
| CLI-06 | SRS access rule, restricted flag, 4 hour break-glass with 3 working day review | Expiry mid-session; missing reason; every clinical read audited |
| CLI-07, 08 | Timeline is correct; attachments are scanned | Infected file never opens (AC-14) |
| CLI-09 (S) | Summary, referral, certificate print | Unsigned note cannot print as final |
| RX-01, 02 | Catalog search within 500 ms; all dosing fields validated | Inactive medicine |
| RX-03 | Allergy, duplicate ingredient and interaction warnings; override needs reason (AC-10) | Same ingredient in a combination brand; screen states checks are limited |
| RX-04 | Issued prescription immutable; change supersedes | Supersede after part dispensing (R3) |
| LAB-01 | Ranges by age and sex, critical limits | No matching range: show "no range", never guess |
| LAB-02, 03 | Orders, payment before sample (BR-19), barcodes, custody events | Manager override with reason; lost sample means free recollection |
| LAB-04 | Manifest received item by item | Missing or damaged item |
| LAB-05 | Different person verifies (AC-11) | Verifier returns result; non-numeric value |
| LAB-06 | No acknowledgement in 30 minutes escalates | Job run twice escalates once |
| LAB-07 | Versioned PDF with verification code; old versions kept | Code lookup reveals no patient details |
| RPT-03 | Turnaround, pending, rejected | Scope filter |

### Notifications (R0 to R2)

| SRS ID | Passes when | Edge cases |
|---|---|---|
| NTF-01 | Messages go through a queue, retry up to 5 times, and failures are visible to operators | Provider down; job delivered twice sends once |
| NTF-02 | Templates are editable; no diagnosis, result or medicine name appears in SMS or email | A test renders every template with clinical data present |
| NTF-03 | Service messages are always sent; marketing needs consent and honours opt-out | Consent withdrawn while a message is queued |

The event, recipient and channel table in SRS 7.11 applies.

R3 (PHM-01 to 07, RPT-04, AC-12, AC-13) and R4 (RPT-05, RPT-07) are detailed when those releases start.

## 7. Business rules

BR-01 to BR-19, cancellation (4.3), invoice and cash (4.4), families (4.5) and lab rules (4.6) apply as written. Each rule needs unit tests on **both sides of its boundary**. Settings marked `*` in the SRS are read from the `settings` table, never hard-coded.

Money results for AC-05 (fee PKR 1,500 fully paid):

| Case | Kept | Returned or credited |
|---|---|---|
| Patient cancels 4 hours or more before | 0 | 1,500 |
| Patient cancels later, or no-show | 750 | 750 |
| Organization or doctor cancels | 0 | 1,500 or free move |
| Patient leaves unseen | Branch Manager decides | The rest |

## 8. Data requirements and validations

- Tables, columns and constraints: SRS section 10. Money is `DECIMAL(12,2)`; times are UTC; public IDs are ULIDs.
- Field rules: SRS 11.3, enforced on the server even when the screen already checked.
- Retention: SRS 8.3. Nothing clinical or financial is hard-deleted by users.
- Mobile is stored in `+<country>` format; CNIC as 13 digits, encrypted, searched by keyed hash.

## 9. Error handling

Format and codes: SRS 11.2. Every error returns `code`, safe `message`, `request_id`, and `fields` for forms.

| Case | Behaviour |
|---|---|
| Stale record | 409 `STALE_VERSION`; screen offers reload and keeps typed input |
| Slot lost | 409 `SLOT_TAKEN`; fresh slots shown |
| Network timeout on money action | Retry with the same Idempotency-Key |
| SMS or email down | Booking and payment succeed; job retries 5 times; staff see failures |
| Storage or scanner down | Upload fails clearly or stays quarantined |
| Unexpected fault | 500 `INTERNAL_ERROR`; details only in scrubbed logs |

## 10. Security, privacy and performance

SEC-01 to SEC-11, NFR-01 to NFR-08 and SRS 8.3 apply in full. Release blockers:

- Cross-branch and cross-patient tests pass (SEC-05).
- No patient data in URLs, logs or error reports (SEC-08): checked by a test that scans captured logs.
- No secrets in Git (SEC-09): secret scan in CI.
- Uploads: PDF, JPG, PNG up to 5 MB, content checked, scanned, links expire in 5 minutes (SEC-06).

## 11. Acceptance

A requirement is done when its row above passes as an automated test (or a recorded manual check for printing and usability), its SRS AC item passes, and the Definition of Done in `phases.md` is met.