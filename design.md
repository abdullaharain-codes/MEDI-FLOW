# MediFlow: UI/UX Design

Scope: screens for R0 to R2. Requirements: SRS section 12.

## 1. Principles

1. **Clear before pretty.** Staff use these screens all day.
2. **Safety is visible.** Patient identity, allergies, branch and status are always in view.
3. **One main action per screen.**
4. **Never lose typed data**, after errors or a session lock.
5. **Keyboard first** for the front desk; **phone first** for public and patient pages.
6. Irreversible actions state their effect before confirming.

## 2. User journeys

| Who | Journey |
|---|---|
| New patient | Home -> choose city, branch, doctor -> pick slot -> OTP -> patient details -> payment choice -> confirmation with reference |
| Returning patient | Sign in -> appointments -> reschedule, cancel, upload proof, read report |
| Receptionist | Search -> register if not found -> book or walk-in -> check in -> token slip |
| Cashier | Open shift -> collect payments -> review proofs -> close shift |
| Nurse | Triage list -> record vitals |
| Doctor | My queue -> call -> timeline -> note -> diagnosis -> prescription and orders -> sign |
| Lab | Collect -> label -> (manifest) -> enter result -> another person verifies |
| Manager | Dashboard -> approvals -> rosters -> reports |

## 3. Navigation

- **Public:** top bar: Doctors, Branches, Services and tests, Sign in, **Book appointment**.
- **Patient portal** (bottom tabs on phones): Appointments, Payments, Reports, Prescriptions, Account (family, profile).
- **Staff:** left sidebar showing only permitted areas; top bar with global patient search, active branch switcher, notifications, user menu.

## 4. Screens

| ID | Screen | Route | Rel | Key content |
|---|---|---|---|---|
| S-01 | Staff sign-in and MFA | `/staff/sign-in` | R0 | Password, code, recovery code |
| S-02 | Accept invite, reset | `/staff/accept-invite, /staff/reset-password` | R0 | Password rules, authenticator QR |
| S-03 | Staff and roles | `/staff/admin/users` | R0 | List, invite, assign scope |
| S-04 | Organization and branches | `/staff/admin/org` | R0 | Branch states, rooms |
| P-01 | Home | `/` | R1 | Search for doctor or service, cities |
| P-02 | Doctors and profile | `/doctors` | R1 | Filters, fee, next free slot |
| P-03 | Branches | `/branches` | R1 | Address, hours, map link |
| P-04 | Booking | `/book` | R1 | Steps, hold countdown, fee, rules |
| P-05 | Patient sign-in | `/sign-in` | R1 | OTP |
| U-01 | My appointments | `/portal` | R1 | Upcoming first, actions |
| U-02 | Payments and proofs | `/portal/payments` | R1 | Balance, upload, proof status |
| U-03 | Family and profile | `/portal/account` | R1 | Dependants, claim code |
| R-01 | Search and register | `/staff/patients` | R1 | Duplicate warning |
| R-02 | Calendar and booking | `/staff/calendar` | R1 | Doctor columns, slot states |
| R-03 | Check-in and queue | `/staff/queue` | R1 | Tokens, delay, walk-ins |
| R-04 | Token display | `/staff/display` | R1 | Token and room only, no names |
| C-01 | Shift | `/staff/shift` | R1 | Float, count, variance |
| C-02 | Proof worklist | `/staff/proofs` | R1 | Image beside claim, age, countdown |
| C-03 | Invoice and payment | `/staff/invoices` | R1 | Lines, balance, methods, print |
| C-04 | Refunds and adjustments | `/staff/refunds` | R1 | Requests and states |
| MG-01 | Rosters and leave | `/staff/rosters` | R1 | Templates, affected bookings |
| MG-02 | Approvals | `/staff/approvals` | R1 | Amount, reason, requester |
| MG-03 | Prices and settings | `/staff/admin/settings` | R1 | Effective dates |
| MG-04 | Reports and audit | `/staff/reports` | R1 | Filters, export |
| N-01 | Triage and vitals | `/staff/triage` | R2 | Checked-in list |
| DR-01 | My queue | `/staff/doctor` | R1 | Call, start, complete (R1 only) |
| DR-02 | Patient timeline | `/staff/doctor/patients/[id]` | R2 | Visits, results, medicines |
| DR-03 | Encounter | `/staff/encounters/[id]` | R2 | Note, vitals, diagnosis, autosave, sign |
| DR-04 | Prescription and orders | inside DR-03 | R2 | Warnings, override reason |
| L-01 | Collection and samples | `/staff/lab` | R2 | Labels, rejection |
| L-02 | Manifests | `/staff/lab/manifests` | R2 | Item-by-item receive |
| L-03 | Result entry | `/staff/lab/results` | R2 | Ranges, flags |
| L-04 | Verification | `/staff/lab/verify` | R2 | Who entered, return or release |
| U-04 | Reports and prescriptions | `/portal/records` | R2 | Download |

URLs use public IDs only; never names, mobiles or CNIC.

## 5. Components

| Component | Behaviour |
|---|---|
| `PatientBanner` | Name, MRN, age, sex, allergies (red text and icon); "No known allergies" differs from "Not recorded" |
| `BranchBadge` | Active branch on every staff screen |
| `StatusBadge` | Text plus icon plus colour, one mapping for all statuses |
| `DataTable` | Server paging, filters, keyboard rows, empty and error states |
| `FormField` | Label, hint, error linked for screen readers |
| `MoneyText`, `DateText` | `PKR 1,500`, `23 Dec 2026` |
| `SlotPicker` | Free, held, booked, past; refreshes on conflict |
| `ConfirmDialog` | States the effect; reason field when required |
| `FileUpload` | Type and size check, progress, "scanning" state |
| `SessionLock` | Overlay to sign in again without losing the page |
| `Toast` | Success only; errors stay on the page |

## 6. Interactions and forms

- Validate on leaving a field and on submit; move focus to the first error.
- Disable submit while sending; the same Idempotency-Key is reused on retry.
- Required fields are marked in words, not colour.
- Shortcuts for staff: `/` search, `N` new patient, `Esc` close. Shortcuts are off while typing.
- Barcode scanners act as keyboard input ending with Enter.

| Form | Main fields |
|---|---|
| Register patient | Name, gender, DOB or age, mobile, CNIC, address, emergency contact |
| Book | Branch, service, doctor, slot, patient, payment choice |
| Proof | Amount, method, reference, payer, transfer date, file |
| Payment | Method, amount, account, reference, invoices |
| Vitals | BP, pulse, temperature, weight, height, oxygen saturation, with units |
| Note | Complaint, history, examination, assessment, plan, follow-up |
| Prescription line | Medicine, dose, route, frequency, duration, quantity, instructions |

## 7. States

| State | Pattern |
|---|---|
| Loading | Skeleton shaped like the content; button spinner for actions |
| Empty | What this is, and the next action ("No appointments yet. Book one") |
| Error | Plain message, what to do, retry, request ID |
| Success | Short toast and updated row |
| Stale data | "Changed by someone else. Reload" with input kept |
| Offline | Banner; no action is queued silently. Staff use paper fallback |
| No permission | "Not found" page |

## 8. Responsive

| Width | Behaviour |
|---|---|
| 360 to 767 px | One column, bottom tabs for patients, tables become cards, sticky main button |
| 768 to 1199 px | Collapsed sidebar, two columns |
| 1200 px and above | Full sidebar; proof image beside form; timeline beside note |

## 9. Accessibility (WCAG 2.2 AA)

Full keyboard use with visible focus; contrast at least 4.5:1 for text; labels on every input; errors announced and not shown by colour alone; targets at least 44 px on touch; respects reduced motion; works at 200% zoom.

## 10. Visual language

**Font:** Inter, self-hosted with `next/font`. Tabular numbers for money. Keep all text in a translation file so Urdu can follow.

| Style | Size / line height | Weight |
|---|---|---|
| Page title | 24 / 32 px | 600 |
| Section | 18 / 28 px | 600 |
| Body | 16 / 24 px (patient), 14 / 20 px (staff tables) | 400 |
| Caption | 12 / 16 px | 500 |

| Token | Value | Use |
|---|---|---|
| `primary` | `#0F766E` | Main actions, links |
| `primary-hover` | `#115E59` | Hover |
| `text` | `#0F172A` | Body |
| `text-muted` | `#475569` | Secondary |
| `surface` | `#FFFFFF` | Cards |
| `background` | `#F8FAFC` | Page |
| `border` | `#E2E8F0` | Dividers |
| `border-input` | `#64748B` | Field outlines |
| `success` | `#15803D` | Paid, verified |
| `warning` | `#92400E` | Pending, review |
| `danger` | `#B91C1C` | Critical, allergy, destructive |
| `info` | `#1D4ED8` | Information |

Spacing scale: 4, 8, 12, 16, 24, 32, 48 px. Radius: 8 px controls, 12 px cards. Light theme only for MVP.

## 11. Google Stitch workflow

```
reference-design/
├── README.md          # "Visual reference only. Never import. Delete before deployment."
├── DESIGN.md          # exported from Stitch (design tokens)
└── <screen-id>/       # e.g. P-04/  -> screen.png and code.html
```

Note: Stitch's `DESIGN.md` stays **inside** `reference-design/`. This file is the product's `design.md`; keeping them apart avoids a name clash on Windows.

1. Paste the base prompt, then one screen prompt. Use invented data.
2. Generate phone and desktop versions.
3. Check against this file: states, contrast, patient banner, no invented features.
4. Export into the screen's folder and approve it.
5. The coding AI **looks** at it and rebuilds it with our own components. No copying, importing or calling.

Order of authority if they differ: SRS, then this file, then the Stitch image.

**Base prompt**

> Design for MediFlow, an outpatient clinic system in Pakistan. Calm, modern, accessible (WCAG 2.2 AA). Font Inter. Primary #0F766E, text #0F172A, background #F8FAFC, white cards, 8 px radius. Dates like 23 Dec 2026, money like PKR 1,500. Status always has text and an icon. Invented names only. No features beyond those I list.

**First screen prompts**

| Screen | Prompt |
|---|---|
| P-04 | Phone-first booking: steps for doctor, slot, verify, patient, payment; a 10 minute hold countdown; fee and cancellation rules; choice of "Pay at branch" or "Upload transfer proof" |
| R-01 | Desktop patient search by MRN, mobile, CNIC or name, with results, duplicate warning and register form |
| R-03 | Desktop queue with token, patient, slot time, status, late marker, check-in and call actions, doctor delay |
| C-02 | Proof worklist; image on the left, claimed amount, reference, date on the right; Accept, Reject, Request resubmission |
| DR-03 | Encounter with patient banner and allergies, vitals, note sections, diagnosis, prescription with warning, autosave, Sign button |

Each screen also needs its loading, empty and error views.
