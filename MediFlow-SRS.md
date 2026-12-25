# MediFlow Software Requirements Specification, Version 5.0 (Final) 

Dec 23, 2026 · @Abdullah 

## 1. About this document and the business 

MediFlow runs outpatient care for one healthcare organization with branches in several Pakistani cities: booking, visits, lab, pharmacy and money in one system. This version is the single baseline for design, development and testing. It replaces SRS v4.0, the Database Design v1.0 and all earlier versions. 

**How to read it.** Clients: sections 1 to 6 and 15. Developers and testers: all sections. “Must” applies to every requirement unless marked (S), for “should”. R0 to R4 are releases (section 15). 

### Business goals 

- A patient books online or at the desk and is never double-booked. 

- One patient record follows the patient to every branch. 

- Every rupee received is traceable to a cashier, a shift and an invoice. 

- Clinical and financial history cannot be silently changed. 

- Managers see each branch’s appointments, money and stock. 

### Scope 

|In scope|Not in scope|
|---|---|
|Public website, patient portal and staff portal|Inpatient care, wards, theatre|
|Registration, appointments, walk-ins and queue|Telemedicine and native mobile apps|
|Clinical records, prescriptions and lab|Radiology image storage|
|Pharmacy sales and stock|Insurance and corporate panel billing|
|Invoices, cash, transfer proofs, refunds and shifts|Online payment gateway|
|Notifications, reports, audit and data export|AI features, FHIR API, multi-organization SaaS|



Excluded items are not to be built “just in case”. Each needs a new change request. 

### Assumptions 

- One organization, one installation, one database. Currency PKR, timezone Asia/Karachi. 

- • Launch size: up to 10 branches. Design size: 25 branches, 300 concurrent users, 500,000 patients. 

- Branches have internet, printers and modern browsers. There is no offline mode. 

- The interface is English at launch. Text is kept translatable so Urdu can follow. 

1 / 38 

- This is a portfolio build held to client standards. Demo environments use invented data only. 

- • Policy values such as fees, time limits and percentages are sensible defaults. The organization can change them in settings. 

**External confirmations.** Tax, privacy, clinical and pharmacy law need a qualified local adviser. The design works either way, and section 15 makes each confirmation a go-live gate. 

## 2. Key decisions 

Every blocker from the v4.0 review is decided here; later sections carry the detail. 

|ID|Question|Decision|Reason|
|---|---|---|---|
|D-01|Depend on<br>older SRS<br>versions?|No. This document is self-contained.|One source of truth.|
|D-02|Login and user<br>management|Full Identity requirements added (7.1). Staff use<br>password plus authenticator code; patients use<br>a one-time code.|Needed before any other<br>module.|
|D-03|Billing before<br>payments|Invoices, payments, allocations, refunds and<br>cashier shifts move to R1. A booking creates an<br>invoice.|Money cannot be taken<br>without something to<br>apply it to.|
|D-04|Medicine list|The medicine catalog moves to R2 with<br>prescriptions.|Doctors need it to<br>prescribe.|
|D-05|Drug<br>interaction<br>checks|Allergy, duplicate ingredient and an<br>organization-maintained interaction list. No<br>third-party database.|A licensed database is an<br>extra cost and<br>dependency.|
|D-06|OTP channel|SMS through a local provider, with email as<br>fallback. Patients with neither are served at the<br>desk.|Works for all patients.|
|D-07|Who sees<br>clinical history|Treating staff only, with audited emergency<br>access (section 3).|Continuity of care without<br>open browsing.|
|D-08|Booking and<br>refund policy|Defined in section 4 with editable defaults.|Removes guesswork from<br>the code.|
|D-09|Insurance and<br>panels|Out of scope.|A separate billing system<br>in itself.|
|D-10|FBR fiscal<br>invoicing|Invoice fields and an adapter are built in R1.<br>Live integration is switched on if the tax adviser<br>requires it, before any real invoice.|Applicability is contested,<br>and retrofitting is costly.|



2 / 38 

|ID|Question|Decision|Reason|
|---|---|---|---|
|D-11|Diagnosis<br>coding|ICD-11, with WHO attribution and unchanged<br>codes. Free-text diagnosis is also allowed.|Its licence<br> permits use<br>inside software, including<br>commercial use.|
|D-12|Record<br>identifiers|Internal BIGINT keys; public ULIDs in URLs and<br>APIs.|Fast joins without<br>guessable links.|
|D-13|Preventing<br>double<br>booking|Fixed slots per doctor session, with one unique<br>database row per claimed slot.|The database enforces it.|
|D-14|Lab<br>verification|Always required, by a person other than the<br>one who entered the result.|One rule, safer results.|
|D-15|Sessions and<br>web apps|One Next.js app for public, patient and staff<br>areas. Server-side sessions in secure cookies; no<br>tokens in browser storage.|Simple and revocable.|
|D-16|Hosting|Singapore cloud region, backups copied to a<br>second region, Docker so it can move.|The AWS UAE region was<br>still disrupted<br> as of late<br>November 2026. Privacy<br>law may later require in-<br>country hosting.|
|D-17|AI and FHIR|Removed from this product version.|No current user or<br>business need.|



Stack: Next.js, React and TypeScript; Python with FastAPI, Pydantic 2, SQLAlchemy 2 and Alembic; MySQL 8.4 LTS; Redis; Celery; S3-compatible private storage; ClamAV; Docker. Use currently supported releases and pin exact versions at project start. 

## 3. Users, roles and permissions 

Access is permission-based: a role is a bundle of permissions, and each assignment has a scope (organization, city or branch). The server checks every request. 

|Role|Scope|Main job|
|---|---|---|
|Organization Owner|Organization|Settings, users, prices, high-value approvals|
|Medical Director|Organization or city|Clinical governance and access review|
|City Manager|City|Branch oversight and reports|
|Branch Manager|Branch|Operations, rosters, branch approvals|
|Doctor|Assigned branches|Consultation, orders, prescriptions|



3 / 38 

|Role|Scope|Main job|
|---|---|---|
|Nurse|Branch|Triage and vitals|
|Receptionist|Branch|Registration, booking, check-in, queue|
|Cashier|Branch|Invoices, payments, proofs, shifts|
|Lab Technician|Lab or branch|Samples and result entry|
|Lab Verifier|Lab|Verify and release results|
|Pharmacist|Pharmacy|Dispensing, sales and stock|
|Patient / Guardian|Own and linked records|Book, upload proof, view own information|
|Visitor|Public|Browse and start booking|



One person may hold several roles. No one may approve their own request or verify their own lab result. 

### Permission matrix 

|Action|Allowed roles|
|---|---|
|Manage organization, cities, branches, global<br>prices|Owner|
|Create staff accounts and assign roles|Owner; Branch Manager for Nurse, Receptionist,<br>Cashier, Lab Technician, Pharmacist in own<br>branch|
|Manage rosters and doctor leave|Branch Manager; Doctor requests own leave|
|Register and edit patient demographics|Receptionist, Branch Manager; Patient for own<br>contact details|
|Request patient merge|Receptionist|
|Approve patient merge or unmerge|Branch Manager, Medical Director|
|Book, reschedule, cancel, check in|Receptionist, Branch Manager; Patient within<br>policy (not check-in)|
|Read and write clinical notes and diagnoses|Doctor (access rule below)|
|Record vitals|Nurse, Doctor|
|Order lab tests|Doctor; Receptionist for direct-access tests|
|Enter lab results|Lab Technician|



4 / 38 

|Action|Allowed roles|
|---|---|
|Verify and release results|Lab Verifier|
|Issue prescriptions|Doctor|
|Dispense and sell medicines|Pharmacist|
|Request stock adjustment or transfer|Pharmacist|
|Approve stock adjustment or transfer|Branch Manager|
|Issue invoices, record payments, decide proofs|Cashier|
|Request refund, credit note, discount, void,<br>reversal or write-off|Cashier|
|Approve refund, credit note, void or reversal<br>(write-offs: Owner only)|Branch Manager up to PKR 10,000; Owner above|
|Approve a requested discount|Branch Manager up to 20%; Owner above|
|Review break-glass access|Medical Director|
|View reports|Owner all; City Manager city; Branch Manager<br>branch|
|Export organization data|Owner, with a second Owner or Medical Director<br>approving|
|View audit log|Owner, Medical Director|



If an approver is absent, the next level up approves remotely. A small organization must still name two approvers. 

### Clinical access rule 

- A doctor sees a patient’s full history, from all branches, when the patient has an appointment with that doctor today, or that doctor treated them in the last 30 days. 

- A nurse sees vitals, allergies and current medicines for patients checked in at the nurse’s branch today. 

- A pharmacist sees the prescription and allergies. Lab staff see their orders and relevant clinical remarks. 

- Receptionists, cashiers, managers and the Owner see no clinical notes or results. 

- The Medical Director may read records for governance; each read needs a reason and is logged. 

- • **Break-glass:** a doctor may open any record in an emergency by giving a reason. Access lasts 4 hours, and the Medical Director reviews it within 3 working days. 

- A doctor may mark an encounter **Restricted** . Others then need break-glass to open it. 

5 / 38 

## 4. Business rules and operating policies 

These are the default policies. Values marked * are editable settings; changes apply to new bookings only. 

### 4.1 Booking 

|Rule|Policy|
|---|---|
|BR-01 Booking window|Online: from 1 hour* to 30 days* before the slot.<br>Desk: any open slot.|
|BR-02 Slot length|Set per doctor session; default 15 minutes*.|
|BR-03 Slot hold|10 minutes* while the patient completes booking,<br>then released.|
|BR-04 One place at a time|A doctor cannot have overlapping sessions,<br>including across branches. Sessions at different<br>branches need a 60 minute* gap.|
|BR-05 Patient clash|A patient cannot hold two appointments that<br>overlap.|
|BR-06 Unpaid limit|At most 2* future unpaid online bookings per<br>patient.|
|BR-07 Repeat no-shows|After 3* no-shows in 90 days, online booking<br>requires prepayment.|
|BR-08 Price lock|The fee is fixed on the invoice at booking. Later<br>price changes do not affect it.|
|BR-09 Price order|Branch price, else city price, else organization price.|
|BR-10 Follow-up|A visit to the same doctor and branch within 7 days*<br>of a completed paid visit is free, once.|



### 4.2 Payment 

Two choices are offered: **pay at branch** (booking confirmed at once) or **upload transfer proof** . 

|Rule|Policy|
|---|---|
|BR-11 Who settles|Only a cashier creates a payment. Uploading proof<br>never marks anything paid.|
|BR-12 Proof availability|Offered only if the slot is at least 6 hours* away.<br>Where prepayment is required (BR-07 or the service<br>setting), pay at branch is not offered online.|



6 / 38 

|Rule|Policy|
|---|---|
|BR-13 Review time|Cashier decides within 4 working hours*.|
|BR-14 Not reviewed in time|2 hours before the slot, the booking is confirmed<br>and flagged “verify at desk”.|
|BR-15 Rejected proof|Booking stays confirmed as payment due, and the<br>patient may resubmit. A resubmission request or<br>infected file is treated the same way. For<br>prepayment-required cases, resubmit within 2<br>hours* or the booking is cancelled.|
|BR-16 Duplicate reference|The same bank or wallet reference cannot be<br>accepted twice. An identical file raises a warning.|
|BR-17 Verification|The cashier checks the organization’s bank or wallet<br>statement, not only the image.|
|BR-18 Overpayment|Extra money becomes patient credit, usable later or<br>refundable.|
|BR-19 Payment before service|Consultation fees are collected at check-in; lab and<br>pharmacy before sample or handover. A Branch<br>Manager may override with a reason (for example,<br>emergencies).|



### 4.3 Cancellation and refunds 

|Situation|Paid booking|Unpaid booking|
|---|---|---|
|Patient cancels 4 hours* or more|100% refund or credit|No charge|
|before|||
|Patient cancels later, or no-show|50%* kept, rest refunded or<br>credited|No charge; late cancel<br>and no-show are|
|||recorded|
|Organization or doctor cancels|100% refund, credit or free move|No charge|
|Patient leaves before being seen|Branch Manager decides|No charge|



- An unpaid invoice for a cancelled or missed booking is voided. Patients may reschedule twice*, at least 4 hours before the slot. 

- A Branch Manager may waive the cancellation fee with a reason. 

- Refunds are paid in cash or by bank/wallet transfer, within 7 working days*, with a reference. 

7 / 38 

### 4.4 Invoices and cash 

- Invoice numbers are branch and year based (for example <mark>LHR01-2027-000123</mark> ), never reused. 

- Issued invoices are never edited or deleted. Corrections use a credit note or a void. Void is allowed only when nothing is paid. 

- Order of calculation: price × quantity, then discount, then tax. Each line rounds to 2 decimals; the invoice total rounds to the nearest rupee with a visible rounding line. 

- Tax rates come from the branch tax profile; the default is 0% until the adviser confirms. 

- A cashier opens a shift with a counted float before taking money, and closes it with a count. A difference over PKR 500* needs manager sign-off. 

### 4.5 Patients and families 

- Each patient has one MRN. Mobile numbers may be shared within families. 

- An online account can add a new dependant. Linking to an existing record needs a one-time claim code from a visit slip plus date of birth, or ID check at a desk. 

- Guardian access ends on the patient’s 18th birthday unless the patient grants it again. 

- Merges are reversible: the old record points to the surviving one and no history is rewritten. 

### 4.6 Lab and pharmacy 

- Reports reach the portal on release. Doctor-ordered tests marked “doctor review first” are held until the doctor reviews them, or 72 hours*. 

- A critical result is phoned to the ordering doctor. No acknowledgement within 30 minutes* escalates to the Medical Director. 

- Stock is issued first-expiry, first-out. Expired stock cannot be sold. Stock cannot go below zero. 

- A medicine is never sold above the maximum retail price recorded on its batch. 

- Prescription-only medicines need a prescription. Outside prescriptions are uploaded and the prescriber recorded. 

- Controlled medicines need an internal signed prescription and buyer ID, and are listed in a register. 

- Sealed, non-refrigerated items may be returned within 7 days* with manager approval. 

## 5. Workflows 

The normal visit is below; the tables after it define each path and what happens when it fails. 

8 / 38 

#### Every paid service passes through the cashier 



<!-- Start of picture text -->
1. Book or walk in 2. Choose payment Cashier reviews proof<br>Slot or queue token, invoice Transfer proof or at branch Accept, reject or resubmit<br>at branch<br>3. Check in and pay<br>Cashier collects what is due<br>4. Vitals and queue 5. Consultation 6. Lab and pharmacy<br>Nurse records vitals Notes, orders, prescription Pay, then sample or dispense<br>Visit completed 7. Results released<br>Note signed, follow-up set Verified, then to portal<br><!-- End of picture text -->

Lab and pharmacy happen only when ordered. Results may arrive after the visit is completed. 

patient visit flow 

### 5.1 Online booking 

1. The visitor picks city, branch, service or doctor, and an open slot. 

2. They verify by OTP and choose self or a linked dependant. 

3. The system holds the slot, shows fee and cancellation rules, and takes the payment choice. 

4. On confirm it creates the appointment and invoice, and sends the booking reference. 

### 5.2 Walk-in and phone booking 

1. The receptionist searches by MRN, mobile, CNIC or name before creating a record. 

2. Phone bookings use an open slot. Walk-ins take a free slot or join the session queue with a token, up to the session’s walk-in limit. 

3. The cashier collects payment, and the patient gets a slip with token and claim code. 

### 5.3 Queue and consultation 

1. Check-in assigns a token. Booked patients are called in slot order; walk-ins fill gaps. 

2. A patient over 15 minutes* late goes behind those waiting. 

3. The doctor calls the patient, records the encounter, issues orders and prescriptions, and signs the note. 

4. Signing completes the appointment. Unsigned notes raise a reminder after 24 hours. 

9 / 38 

### 5.4 Laboratory 

1. A doctor orders, or a receptionist orders direct-access tests (with any outside referral attached). 

2. The patient pays; the sample is collected and barcoded. 

3. If another branch processes it, it travels on a manifest and is received item by item. 

4. A technician enters results; a different verifier releases the report. 

### 5.5 Pharmacy 

1. The pharmacist opens the prescription or records a counter sale. 

2. The system proposes batches by expiry and shows alerts. 

3. After payment, dispensing reduces stock in one transaction. Part-dispensing keeps the balance open. 

### 5.6 Stock supply 

Goods receipt adds batches. A branch raises a transfer request; the sending Branch Manager approves; stock moves to in-transit; the receiver records quantities and any shortage or damage. 

### 5.7 Exceptions 

|Event|System behaviour|
|---|---|
|Two people pick one slot|First claim wins; the other sees fresh slots.|
|Hold expires|Slot released; the patient restarts.|
|Doctor cancels a session|Manager cancels in bulk; each patient is notified and<br>offered a free move or refund; cashiers get a refund<br>worklist.|
|Doctor running late|Receptionist records the delay; waiting and<br>upcoming patients are notified.|
|Bank reverses an accepted transfer|Payment is reversed with approval; invoice returns<br>to due; original kept.|
|Wrong payment recorded|Same reversal process. No editing or deletion.|
|Sample rejected or lost|Item marked with reason; free recollection; patient<br>notified.|
|Released report is wrong|New report version; patient and doctor notified; old<br>version retained.|
|SMS or email provider down|Jobs retry; booking and care continue; staff see<br>failures.|



10 / 38 

|Event|System behaviour|
|---|---|
|Branch internet down|Use numbered paper forms and receipt book; enter<br>within 24 hours, marked as late entry with the real<br>time.|
|Staff member leaves|Account disabled and sessions ended at once;<br>records keep their name.|



## 6. Status models 

Only the transitions listed here are allowed. Each records who, when and why. 

### Appointment 

|From|To|Trigger|
|---|---|---|
|(new)|Held|Slot picked online|
|Held|Confirmed|Pay at branch chosen|
|Held|Pending Review|Proof uploaded|
|Held|Expired|Hold time ends|
|(new)|Confirmed|Desk booking|
|(new)|Checked-in|Walk-in|
|Pending Review|Confirmed|Proof accepted, rejected without prepayment rule,<br>or BR-14|
|Pending Review|Cancelled|Patient cancels, or BR-15 expires|
|Confirmed|Checked-in|Receptionist|
|Confirmed|Cancelled|Patient within policy, or staff|
|Confirmed|No-show|Session ends without check-in (automatic)|
|No-show|Checked-in|Receptionist correction, same day, with reason|
|Checked-in|In Consultation|Doctor|
|Checked-in|Left|Patient leaves unseen|
|Checked-in|Cancelled|Staff, with reason|
|In Consultation|Completed|Doctor signs note|



Rescheduling keeps the appointment and its status (Confirmed or Pending Review), swaps the slot and records history. 

11 / 38 

### Payment proof 

|From|To|Trigger|
|---|---|---|
|(new)|Submitted|Clean file scan|
|Submitted|Under Review|A cashier claims it; released after 15 idle minutes|
|Under Review|Accepted|Cashier confirms amount; payment created|
|Under Review|Rejected|Reason required|
|Under Review|Resubmission Requested|Reason required; a resubmission is a new proof<br>linked to the old|
|Submitted|Withdrawn|Booking cancelled or expired|



### Invoice 

|From|To|Trigger|
|---|---|---|
|Draft|Issued|Number assigned, lines locked|
|Issued|Partially Paid or Paid|Payment allocations|
|Partially Paid|Paid|Balance reaches zero|
|Paid or Partially Paid|Partially Paid or Issued|Reversal or refund without a matching<br>credit note|
|Issued|Void|Nothing paid; reason required|
|Issued or Partially Paid|Written Off|Owner approval|



Balance = total − credit notes − net allocations − write-off. “Overdue” and “Refunded” are labels worked out from records, not statuses. 

### Other records 

|Record|States|
|---|---|
|Refund|Requested → Approved → Paid Out; or Requested<br>→ Rejected|
|Encounter|Open → Signed. Later changes add amendment<br>versions.|
|Prescription|Draft → Issued → Partly Dispensed → Dispensed;<br>Issued → Superseded or Cancelled|



12 / 38 

|Record|States|
|---|---|
|Lab order item|Ordered → Collected → (In Transit) → Received →<br>In Progress → Resulted → Verified → Released.<br>Exceptions: Rejected → Ordered (recollect);<br>Resulted → In Progress (verifier returns); Cancelled<br>before collection|
|Stock transfer|Requested → Approved → In Transit → Partly<br>Received → Received or Closed Short; Requested →<br>Rejected or Cancelled|
|Stock adjustment|Requested → Approved (stock posts) or Rejected|
|Cashier shift|Open → Closing → Closed (manager sign-off if<br>variance)|
|Branch|Planned → Active<br>Temporarily Closed → Closed<br>⇄|



## 7. Functional requirements 

Each requirement is testable and tagged with its release. Rules in sections 3, 4 and 6 are part of these requirements. 

### 7.1 Identity and access (IAM) 

|ID|Requirement|Rel|
|---|---|---|
|IAM-01|Staff are invited by email and set a password of 12+<br>characters; known breached passwords are refused.|R0|
|IAM-02|All staff sign in with password and authenticator-<br>app code; 10 single-use recovery codes are issued.|R0|
|IAM-03|Patients register and sign in with a 6-digit OTP (SMS<br>or email), valid 5 minutes, 3 tries, at most 3 sends<br>per 15 minutes.|R1|
|IAM-04|Five failed staff sign-ins lock the account for 15<br>minutes and alert the user.|R0|
|IAM-05|Staff sessions lock after 15 idle minutes and end<br>after 12 hours; patient sessions after 30 idle minutes<br>and 7 days.|R0|
|IAM-06|Users can reset passwords by single-use link; lost<br>MFA is reset by a higher role after identity check.|R0|



13 / 38 

|ID|Requirement|Rel|
|---|---|---|
|IAM-07|Authorized users manage roles, permissions and<br>scoped assignments; changes apply on the next<br>request.|R0|
|IAM-08|Users with several branches choose an active<br>branch, shown on every staff screen.|R0|
|IAM-09|Disabling an account ends all its sessions<br>immediately.|R0|
|IAM-10|Users can see and end their own active sessions. (S)|R1|



### 7.2 Organization and catalog (ORG) 

|ID|Requirement|Rel|
|---|---|---|
|ORG-01|Manage organization profile, cities, branches,<br>departments and rooms.|R0|
|ORG-02|Move branches through their states; closing<br>requires no future appointments, open shifts or<br>stock.|R0|
|ORG-03|Manage services and effective-dated prices at<br>organization, city and branch level.|R1|
|ORG-04|Set branch hours, holidays, tax profile, invoice code,<br>payment accounts and policy values.|R1|
|ORG-05|Manage doctor profiles with PMDC registration<br>number, expiry, specialties, languages and public<br>opt-in; expired registration blocks new sessions.|R1|



### 7.3 Public website (WEB) 

|ID|Requirement|Rel|
|---|---|---|
|WEB-01|Show organization, cities, branches, hours, contacts,<br>departments and services without login.|R1|
|WEB-02|Show opted-in doctors with qualifications, specialty,<br>languages, branches and fees; filter by these and by<br>availability.|R1|
|WEB-03|Show lab tests with branch price and preparation<br>instructions.|R2|



14 / 38 

|ID|Requirement|Rel|
|---|---|---|
|WEB-04|Complete booking as in 5.1, with fee, rules and<br>reference shown.|R1|
|WEB-05|Branch page links to an external map and always<br>shows the text address.|R1|



### 7.4 Patient registry and portal (PAT) 

|ID|Requirement|Rel|
|---|---|---|
|PAT-01|Create one record per patient with a unique MRN;<br>name, gender, date of birth or age are required;<br>mobile and CNIC optional.|R1|
|PAT-02|Search by MRN, mobile, CNIC, or name plus age or<br>gender.|R1|
|PAT-03|Warn of possible duplicates before saving.|R1|
|PAT-04|Request, approve, merge and unmerge duplicate<br>records with full history.|R1|
|PAT-05|Link accounts and dependants as in 4.5; revoke<br>links.|R1|
|PAT-06|Record consent with text version, date and channel;<br>capture marketing consent separately.|R1|
|PAT-07|Log requests for access, correction or export; track<br>to completion within 30 days*.|R2|
|PAT-08|Portal shows appointments, invoices, receipts and<br>proof status, and allows reschedule and cancel.|R1|
|PAT-09|Portal shows released reports, issued prescriptions<br>and visit summaries (diagnosis and advice). Doctors’<br>working notes are not shown.|R2|



### 7.5 Scheduling and queue (SCH) 

|ID|Requirement|Rel|
|---|---|---|
|SCH-01|Define weekly session templates and dated sessions<br>with branch, doctor, time, slot length and walk-in<br>limit.|R1|



15 / 38 

|ID|Requirement|Rel|
|---|---|---|
|SCH-02|Manage leave, holidays and one-off changes; flag<br>affected bookings.|R1|
|SCH-03|Enforce BR-01 to BR-07 under concurrent use.|R1|
|SCH-04|Book, reschedule, cancel and check in using section<br>6 transitions.|R1|
|SCH-05|Cancel or move a whole session in bulk with notices<br>and refunds.|R1|
|SCH-06|Provide reception and doctor queue views, updating<br>within 10 seconds, and a token display with no<br>patient names.|R1|
|SCH-07|Record check-in, called, start and end times.|R1|



### 7.6 Billing and payments (BIL) 

|ID|Requirement|Rel|
|---|---|---|
|BIL-01|Create charge items from bookings, lab orders,<br>dispensing, sales and manual services.|R1|
|BIL-02|Issue invoices from charge items with per-branch<br>numbering and locked price, discount and tax<br>snapshots.|R1|
|BIL-03|Record cash, bank transfer, wallet and card-terminal<br>payments; card data is never stored.|R1|
|BIL-04|Allocate one payment to one or more invoices;<br>support part payments and patient credit.|R1|
|BIL-05|Provide a proof worklist with claim, accept, reject<br>and resubmit.|R1|
|BIL-06|Print 80 mm receipts and A4 invoices; reprints are<br>marked “Duplicate”.|R1|
|BIL-07|Request and approve discounts, refunds, credit<br>notes, reversals, voids and write-offs.|R1|
|BIL-08|Open and close cashier shifts and report variance.|R1|
|BIL-09|Provide a fiscal adapter with status, fiscal number,<br>QR data and retry queue; disabled until D-10 is<br>confirmed.|R1|



16 / 38 

|ID|Requirement|Rel|
|---|---|---|
|BIL-10|Make every money action safe to retry without<br>i|R1|
||double posting.||



### 7.7 Clinical records (CLI) 

|ID|Requirement|Rel|
|---|---|---|
|CLI-01|Open an encounter from a checked-in appointment.|R2|
|CLI-02|Record vitals with units and range checks.|R2|
|CLI-03|Record complaint, history, examination,<br>assessment, plan and follow-up date; autosave<br>drafts.|R2|
|CLI-04|Record diagnoses (ICD-11 or text), problems and<br>allergies, including “no known allergies”.|R2|
|CLI-05|Sign and lock notes; amendments create a new<br>version with reason.|R2|
|CLI-06|Enforce the clinical access rule, restricted<br>encounters and break-glass review.|R2|
|CLI-07|Show a patient timeline of visits, results and<br>medicines.|R2|
|CLI-08|Attach scanned documents to a record.|R2|
|CLI-09|Print visit summary, referral letter and medical<br>certificate. (S)|R2|



### 7.8 Prescriptions (RX) 

|ID|Requirement|Rel|
|---|---|---|
|RX-01|Maintain medicine catalog: generic, brand,<br>ingredients, strength, form, pack size, prescription-<br>only and controlled flags.|R2|
|RX-02|Write prescriptions with dose, route, frequency,<br>duration, quantity and instructions.|R2|
|RX-03|Warn on allergy, duplicate ingredient and listed<br>interactions; overriding needs a reason. Show that<br>checks are limited.|R2|



17 / 38 

|ID|Requirement|Rel|
|---|---|---|
|RX-04|Issued prescriptions are immutable; changes|R2|
||supersede them. Print A5 or A4.||



### 7.9 Laboratory (LAB) 

|ID|Requirement|Rel|
|---|---|---|
|LAB-01|Manage tests, panels, parameters, specimen types,<br>units, reference and critical ranges by age and sex,<br>turnaround and preparation.|R2|
|LAB-02|Create doctor and direct-access orders as in 5.4.|R2|
|LAB-03|Print barcoded sample labels; record every custody<br>event.|R2|
|LAB-04|Send and receive transport manifests with missing<br>or damaged items.|R2|
|LAB-05|Enter, verify and release results; flag abnormal and<br>critical values.|R2|
|LAB-06|Track critical-result acknowledgement and<br>escalation.|R2|
|LAB-07|Generate versioned PDF reports with a verification<br>code.|R2|



### 7.10 Pharmacy and inventory (PHM) 

|ID|Requirement|Rel|
|---|---|---|
|PHM-01|Manage suppliers, goods receipts (batch, expiry,<br>cost, retail price) and supplier returns.|R3|
|PHM-02|Keep stock in base units with an append-only<br>movement ledger.|R3|
|PHM-03|Dispense and sell as in 4.6 and 5.5; print labels and<br>receipts.|R3|
|PHM-04|Handle customer returns, quarantine, disposal,<br>counts and approved adjustments.|R3|
|PHM-05|Request, approve, send and receive inter-branch<br>transfers.|R3|



18 / 38 

|ID|Requirement|Rel|
|---|---|---|
|PHM-06|Alert on low stock and expiry within 90 days*.|R3|
|PHM-07|Keep a controlled-medicine register.|R3|



### 7.11 Notifications (NTF) 

|Event|Recipient|Channel|Rel|
|---|---|---|---|
|OTP, invite, password reset|User|SMS or email|R0–R1|
|Booking confirmed, changed, cancelled|Patient|SMS, email|R1|
|Reminder 24 hours and 2 hours before|Patient|SMS|R1|
|Proof received, accepted, rejected|Patient|SMS, in-app|R1|
|Payment receipt, refund status|Patient|Email or SMS|R1|
|Proof or approval waiting|Cashier or approver|In-app|R1|
|Report ready, report corrected|Patient, doctor|SMS, in-app|R2|
|Critical result, break-glass review|Doctor, Director|In-app, SMS|R2|
|Low stock, expiry, transfer pending|Pharmacist, Manager|In-app|R3|



- NTF-01: Send through a queue with up to 5 retries, and show failures to operators. 

- NTF-02: Use editable templates; never include diagnoses, results or medicine names in SMS or email. 

- NTF-03: Service messages are always sent; marketing needs consent and opt-out. 

### 7.12 Reports, audit and administration (RPT, AUD) 

|ID|Requirement|Rel|
|---|---|---|
|RPT-01|Daily branch sheet: appointments by status,<br>collections by method, refunds, shift variance.|R1|
|RPT-02|Outstanding balances, discounts and unreviewed<br>proofs.|R1|
|RPT-03|Lab turnaround, pending and rejected samples.|R2|
|RPT-04|Sales, stock on hand, valuation at batch cost, expiry<br>and movements.|R3|
|RPT-05|City and organization dashboards: visits, revenue,<br>no-show rate, waiting time.|R4|



19 / 38 

|ID|Requirement|Rel|
|---|---|---|
|RPT-06|Export reports to CSV, XLSX and PDF, scoped and<br>audited.|R1|
|RPT-07|Approved full organization export in CSV plus files.|R4|
|AUD-01|Log sign-ins, changes, clinical reads, exports, prints,<br>approvals and permission changes.|R0|
|AUD-02|Audit entries cannot be changed by the application;<br>a daily hash checkpoint detects tampering.|R0|
|AUD-03|Search audit by actor, patient, action and date.|R1|
|ADM-01|Import patients, prices, medicines and opening<br>stock from templates, with a dry run and error<br>report.|R1–R3|



## 8. Non-functional, security and privacy requirements 

### 8.1 Performance and reliability 

|ID|Requirement|
|---|---|
|NFR-01|At 50 requests per second sustained and 150 peak:<br>reads ≤ 300 ms and writes ≤ 800 ms for 95% of<br>requests.|
|NFR-02|Patient search over 500,000 records and medicine<br>search over 50,000: ≤ 500 ms for 95%.|
|NFR-03|95% of standard PDFs ready within 10 seconds.|
|NFR-04|API and workers hold no session state on disk or in<br>memory, so instances can be added.|
|NFR-05|Availability 99.5% monthly (about 3.6 hours down),<br>excluding announced maintenance outside branch<br>hours.|
|NFR-06|Recovery point ≤ 15 minutes; recovery time ≤ 4<br>hours.|
|NFR-07|Provider outages do not block booking, care or cash<br>recording.|



20 / 38 

|ID|Requirement|
|---|---|
|NFR-08|A trained receptionist registers and books in under 2<br>minutes; a signed-in patient books in under 90<br>seconds.|



### 8.2 Security 

|ID|Requirement|
|---|---|
|SEC-01|Target OWASP ASVS Level 2; assessment before real<br>patient data, then yearly.|
|SEC-02|TLS 1.2+ with HSTS; database, files and backups<br>encrypted at rest.|
|SEC-03|Passwords hashed with Argon2id; MFA secrets and<br>CNIC encrypted with a managed key; CNIC and<br>mobile search use keyed hashes where encrypted.|
|SEC-04|Session cookies are HttpOnly, Secure and SameSite;<br>state-changing requests carry a CSRF token.|
|SEC-05|Every endpoint checks permission, branch scope<br>and record ownership; automated cross-branch and<br>cross-patient tests block release.|
|SEC-06|Uploads: PDF, JPG or PNG up to 5 MB, content<br>checked, virus scanned before anyone can open<br>them, served by links that expire in 5 minutes.|
|SEC-07|Rate limits on sign-in, OTP, booking, upload, search<br>and export.|
|SEC-08|No patient data in URLs, logs, analytics or error<br>reports.|
|SEC-09|Secrets in a secret manager; CI scans dependencies,<br>containers and code and produces an SBOM.|
|SEC-10|Production access is personal, MFA-protected, least-<br>privilege and logged.|
|SEC-11|A written incident plan names who is told, how<br>evidence is kept and how patients are informed.|



### 8.3 Privacy and retention 

- Collect only what care and billing need. CNIC is optional, except for controlled medicines. 

21 / 38 

- A <u>2026 Chambers guide</u> reports no enacted comprehensive data protection law. Treat health data as sensitive anyway. 

|Data|Keep for|
|---|---|
|Clinical records and reports|10 years after last visit; children until age 28 if<br>longer|
|Medico-legal and death-related records|Indefinitely, under legal hold|
|Financial records|10 years|
|Audit log|6 years|
|Payment proof images|2 years, then deleted; decision record kept|
|OTPs and expired sessions|24 hours and 30 days|



These are project defaults for legal review. The <u>KP clinic standards</u> set shorter minimums for general records and require some cases to be kept much longer. 

## 9. System architecture 

One deployable backend with strict module boundaries; no microservices, Kafka or Kubernetes. 

#### One modular backend, MySQL as the source of truth 



<!-- Start of picture text -->
Browser: public website, patient portal, staff portal<br>One Next.js application<br>Reverse proxy: TLS, rate limits, one web origin<br>FastAPI modular monolith, REST under /api/v1<br>Identity·Organization·Patient ·Scheduling· Billing<br>Clinical·Prescriptions·Laboratory·Inventory<br>Notifications·Reporting · Audit · Files<br>MySQL 8.4 Redis Private object storage<br>All records and outbox Cache, limits, job queue Uploads and PDFs<br>Celery workers External adapters<br>PDFs, scans, messages, timers SMS, email, fiscal<br><!-- End of picture text -->

system architecture 

22 / 38 

Workers use the same code and database as the API, and also run the ClamAV file scan. 

|Module|Owns|
|---|---|
|Identity|Accounts, sessions, MFA, roles, scope checks|
|Organization|Branches, departments, services, prices, settings|
|Patient|Records, identifiers, links, consent, merges|
|Scheduling|Sessions, slots, appointments, queue|
|Billing|Charges, invoices, proofs, payments, refunds, shifts,<br>fiscal|
|Clinical|Encounters, notes, vitals, diagnoses, allergies, break-<br>glass|
|Prescriptions|Medicine catalog, interaction list, prescriptions|
|Laboratory|Catalog, orders, samples, results, reports|
|Inventory|Suppliers, batches, ledger, dispensing, transfers|
|Notifications|Templates, delivery, provider adapters|
|Reporting|Read-only queries and exports|
|Audit|Append-only events and checkpoints|
|Files|Upload, scan, access links|



### Design rules 

- A module writes only its own tables. It asks other modules through their service interface. 

- • Actions that must succeed together (booking + invoice; dispensing + stock) run in one database transaction, coordinated by one application service. 

- Messages and other side effects go to an outbox table in the same transaction and are sent after commit. 

- No external network call happens inside a database transaction. 

- Each endpoint passes one central authorization service, which also filters queries by branch scope. 

- Timed rules (hold expiry, BR-14, no-show, reminders) run as repeatable scheduled jobs that are safe to run twice. 

## 10. Database design 

This is the complete table list with key columns and constraints; the first design task turns it into migrations and an ERD. 

23 / 38 

### 10.1 Conventions 

- InnoDB, utf8mb4. Primary key id BIGINT UNSIGNED. <mark>public_id</mark> CHAR(26) unique on anything exposed by the API. 

- All tables have <mark>created_at</mark> ; changeable ones add <mark>updated_at</mark> , <mark>created_by</mark> , <mark>updated_by</mark> and <mark>version</mark> (optimistic lock). 

- Times are UTC DATETIME(6). Money is DECIMAL(12,2); quantities DECIMAL(12,3); stock base units are integers. 

- <mark>x_id</mark> is a foreign key to table x, with ON DELETE RESTRICT. No cascade deletes on business data. 

- • Statuses are VARCHAR with CHECK constraints matching section 6. 

### 10.2 Organization and identity 

|Table|Key columns and constraints|
|---|---|
|organization|name, legal_name, tax_number; single row|
|cities|name (unique)|
|branches|city_id, code (unique), name, address, phone,<br>timezone, status, tax_profile_id|
|departments, rooms|branch_id, name; unique per branch|
|branch_hours, holidays|branch_id, day or date, open, close|
|settings|scope_type, scope_id, key, value; unique together|
|tax_profiles|name, rate, effective_from|
|payment_accounts|branch_id, type, title, masked_number, active|
|services|code (unique), name, type, prepayment_required,<br>active|
|service_prices|service_id, city_id?, branch_id?, amount,<br>effective_from, effective_to; no overlap (service<br>check under lock)|
|accounts|type (staff, patient), email?, mobile?,<br>password_hash?, status, failed_count, locked_until;<br>staff email unique|
|mfa_devices, recovery_codes|account_id, encrypted secret or code hash, used_at|
|otp_challenges|destination_hash, purpose, code_hash, expires_at,<br>attempts|
|sessions|account_id, token_hash (unique),<br>active_branch_id?, last_seen_at, expires_at,<br>revoked_at|



24 / 38 

|Table|Key columns and constraints|
|---|---|
|auth_tokens|account_id, purpose (invite, reset), token_hash,<br>expires_at, used_at|
|roles, permissions, role_permissions|role name and permission code unique|
|role_assignments|account_id, role_id, scope_type, scope_id; unique<br>together|
|staff_profiles|account_id (unique), employee_code (unique),<br>name|
|doctor_profiles|staff_profile_id (unique), pmdc_number,<br>pmdc_expiry, public_opt_in|
|specialties, doctor_specialties,<br>doctor_languages, doctor_services|doctor to specialty, language and service links|



### 10.3 Patients and scheduling 

|Table|Key columns and constraints|
|---|---|
|patients|mrn (unique), full_name, name_search, gender,<br>dob, dob_estimated, mobile?, address,<br>emergency_contact, registration_branch_id,<br>merged_into_id?, status|
|patient_identifiers|patient_id, type, value_encrypted, value_hash<br>(indexed)|
|account_patient_links|account_id, patient_id, relationship, verified_by,<br>valid_to, revoked_at|
|claim_codes|patient_id, code_hash, expires_at, used_at|
|consents|patient_id, type, text_version, granted, channel, at|
|merge_requests|source_patient_id, target_patient_id, status,<br>requested_by, decided_by, reason|
|data_requests|patient_id, type, status, due_at, handled_by|
|session_templates|doctor_profile_id, branch_id, weekday, start, end,<br>slot_minutes, walkin_limit, valid dates|
|doctor_sessions|doctor_profile_id, branch_id, room_id?, starts_at,<br>ends_at, status, delay_minutes|
|doctor_leave|doctor_profile_id, from, to, status, approved_by|



25 / 38 

|Table|Key columns and constraints|
|---|---|
|appointments|reference (unique), patient_id, doctor_session_id,<br>doctor_profile_id, branch_id, service_id, starts_at?,<br>ends_at?, channel, payment_option, status,<br>hold_expires_at, reschedule_count, verify_at_desk,<br>late_cancel|
|slot_claims|doctor_profile_id, slot_start, appointment_id<br>(unique);**unique (doctor_profile_id, slot_start)**;<br>row deleted when released|
|appointment_history|appointment_id, from, to, old and new time, actor,<br>reason, at|
|queue_entries|doctor_session_id, appointment_id (unique),<br>token_no, checked_in, called, started, ended;<br>unique (session, token)|



Session overlap (BR-04) is checked while the doctor’s row is locked. Patient clash (BR-05) is checked while the patient’s row is locked. 

### 10.4 Billing 

|Table|Key columns and constraints|
|---|---|
|number_sequences|branch_id, type, year, next_value; unique (branch,<br>type, year), locked on use|
|charge_items|patient_id?, branch_id, source_type, source_id,<br>service_id?, description, quantity, unit_price,<br>amount, status; unique (source_type, source_id)|
|invoices|branch_id, patient_id?, buyer_name?,<br>appointment_id?, number, status, subtotal,<br>discount, tax, rounding, total, due_at, issued_at,<br>fiscal_status, fiscal_number, fiscal_qr; unique<br>(branch_id, number)|
|invoice_lines|invoice_id, charge_item_id (unique), description,<br>quantity, unit_price, discount, tax_rate, tax, total|
|payment_proofs|invoice_id, patient_id, file_id, amount_claimed,<br>method, reference, payer_name, transfer_date,<br>status, previous_proof_id, claimed_by, claimed_at|
|proof_decisions|proof_id, decision, reason, decided_by, at,<br>payment_id?|



26 / 38 

|Table|Key columns and constraints|
|---|---|
|payments|branch_id, patient_id?, shift_id,<br>payment_account_id?, method, amount,<br>external_reference, receipt_number, received_by,<br>received_at, status (posted, reversed); unique<br>accepted_reference = (account, reference) for non-<br>cash|
|payment_allocations|payment_id, invoice_id, amount (negative when<br>money is released to credit, refunded or reversed),<br>refund_id?|
|credit_notes|invoice_id, number, amount, reason, approval_id|
|refunds|payment_id, credit_note_id?, amount, method,<br>reference, status, shift_id|
|approvals|type, target_type, target_id, requested_by,<br>decided_by, status, reason; CHECK requester ≠<br>decider|
|cashier_shifts|branch_id, account_id, opening_float, expected,<br>counted, variance, status, signed_off_by; one open<br>per cashier|
|cash_movements|shift_id, type, amount, payment_id?, refund_id?,<br>note|



Patient credit = posted payment amounts minus their net allocations and refunds. <mark>buyer_name</mark> covers anonymous pharmacy sales. 

### 10.5 Clinical, prescriptions and laboratory 

|Table|Key columns and constraints|
|---|---|
|encounters|appointment_id (unique), patient_id,<br>doctor_profile_id, branch_id, status, restricted|
|note_versions|encounter_id, version_no, complaint, history,<br>examination, assessment, plan, follow_up_on,<br>amendment_reason, signed_by, signed_at; unique<br>(encounter, version)|
|vitals|encounter_id?, appointment_id, type, value, unit,<br>recorded_by|
|diagnoses|encounter_id, icd11_code?, icd11_uri?, text,<br>primary|



27 / 38 

|Table|Key columns and constraints|
|---|---|
|problems, allergies|patient_id, description, ingredient_id?, severity,<br>status|
|break_glass|account_id, patient_id, reason, expires_at,<br>reviewed_by, outcome|
|clinical_attachments|patient_id, encounter_id?, file_id, title|
|ingredients, medicines, medicine_ingredients|generic, brand, strength, form, pack_size, rx_only,<br>controlled|
|interactions|ingredient_a_id, ingredient_b_id, severity, advice;<br>unique ordered pair|
|prescriptions|encounter_id?, patient_id?, source (internal,<br>external), file_id?, prescriber_name, status,<br>supersedes_id, signed_at|
|prescription_items|prescription_id, medicine_id, dose, route,<br>frequency, duration, quantity, override_reason|
|lab_tests, lab_parameters, lab_ranges,<br>lab_panels, lab_panel_items|service_id, specimen type, unit, range by sex and<br>age, critical limits, direct_access, review_first|
|lab_orders|patient_id, encounter_id?, branch_id,<br>referrer_name?, referral_file_id?|
|lab_order_items|order_id, test_id, status, processing_branch_id,<br>sample_id?|
|samples|accession (unique), order_id, specimen_type,<br>collected_at|
|sample_events|sample_id, event, branch_id, actor, note, at|
|manifests, manifest_items|from and to branch, courier, dispatched_at; item<br>received, missing or damaged|
|lab_results|order_item_id, parameter_id, version, value, flag,<br>entered_by, verified_by; CHECK verifier ≠ enterer|
|lab_reports|order_id, version, file_id, verification_code,<br>released_at, reviewed_by, portal_visible_at, reason|
|critical_alerts|result_id, notified_at, acknowledged_by,<br>acknowledged_at, escalated_at|



28 / 38 

### 10.6 Inventory and platform 

|Table|Key columns and constraints|
|---|---|
|suppliers|name, licence_no, contact|
|goods_receipts, goods_receipt_lines|branch, supplier, invoice ref; medicine, batch,<br>expiry, quantity, cost, mrp|
|stock_batches|branch_id, medicine_id, batch_no, expiry, cost, mrp,<br>on_hand, quarantined; CHECK quantities ≥ 0; index<br>(branch, medicine, expiry)|
|stock_movements|batch_id, type, quantity, source_type, source_id,<br>actor; append-only, unique per source line|
|dispensings, dispensing_lines|prescription_id?, invoice_id; batch_id, quantity,<br>price|
|sale_returns, sale_return_lines|dispensing_id, approval_id; batch, quantity,<br>restocked|
|supplier_returns, supplier_return_lines|supplier_id, batch_id, quantity, reason|
|stock_adjustments|batch_id, quantity, reason, approval_id|
|transfers, transfer_lines|from and to branch, status; batch, requested, sent,<br>received, discrepancy reason|
|files|storage_key (unique), owner_patient_id?, purpose,<br>mime, size, sha256, scan_status|
|notification_templates, notifications,<br>delivery_attempts|event, channel, recipient, status, attempts|
|outbox_events|type, payload, published_at|
|idempotency_keys|account_id, key, request_hash, response; unique<br>(account, key)|
|audit_events, audit_checkpoints|actor, branch, action, target, reason, request_id, at;<br>daily hash|
|import_jobs, export_jobs|type, status, file_id, requested_by, approval_id|



Stock reservations are not stored: dispensing locks the batch rows and posts in one transaction. 

29 / 38 

## 11. API, integrations, validation and errors 

### 11.1 API conventions 

- REST and JSON under <mark>/api/v1</mark> , with OpenAPI generated from the code and reviewed as a contract. 

- Lists are paginated (default 25, maximum 100), with cursor paging for large sets. 

- Changes send the record <mark>version</mark> ; a stale version returns a conflict. 

- Booking, payment, refund, dispensing and transfer requests require an <mark>Idempotency-Key</mark> . 

- Breaking changes need a new API version. 

|Group|Main resources|
|---|---|
|/auth|otp, sign-in, mfa, sessions, password, invite|
|/public|branches, doctors, services, lab-tests, availability|
|/patient|profile, dependants, holds, appointments, invoices,<br>proofs, reports, prescriptions|
|/reception|patients, merges, appointments, check-in, queue,<br>lab-orders|
|/cashier|shifts, proofs, invoices, payments, refunds, credit-<br>notes|
|/clinical|encounters, notes, vitals, diagnoses, allergies,<br>orders, prescriptions, break-glass|
|/lab|worklist, samples, manifests, results, verification,<br>reports|
|/pharmacy|dispensing, sales, batches, receipts, adjustments,<br>transfers|
|/admin|organization, staff, roles, sessions, prices, settings,<br>approvals, imports, exports, reports, audit|



### 11.2 Error format and codes 

Every error returns <mark>code</mark> , a safe <mark>message</mark> , <mark>request_id</mark> and, for forms, <mark>felds</mark> i . 

|HTTP|Meaning|Example code|
|---|---|---|
|400 / 422|Invalid input|VALIDATION_FAILED|
|401|Not signed in|SESSION_EXPIRED|
|403 / 404|Not allowed; records outside<br>scope answer 404|PERMISSION_DENIED, NOT_FOUND|



30 / 38 

|HTTP|Meaning|Example code|
|---|---|---|
|409|Conflict|SLOT_TAKEN, STALE_VERSION,<br>DUPLICATE_REFERENCE|
|422|Business rule|SHIFT_NOT_OPEN, INSUFFICIENT_STOCK,<br>INVALID_TRANSITION|
|429|Too many requests|RATE_LIMITED|
|500|Unexpected fault; no internal<br>detail shown|INTERNAL_ERROR|



### 11.3 Validation 

|Field|Rule|
|---|---|
|Name|2 to 100 characters; any script|
|Mobile|Pakistani or international, stored as +country format|
|CNIC|13 digits|
|Date of birth|Not future; age ≤ 120|
|MRN|MF-plus 8 digits and a check digit|
|Money|≥ 0, 2 decimals; payments > 0|
|Transfer date|Not future; within 30 days|
|Expiry date|Future at goods receipt|
|Vitals|Hard limits reject impossible values; soft limits warn|
|Free text|Length-limited and escaped on display|



The server validates everything again, whatever the screen checked. 

### 11.4 Integrations 

|Integration|Choice|If it fails|
|---|---|---|
|SMS|Local provider with a registered sender name;<br>monthly cost cap and alert|Retry, then email; OTP offers<br>email|
|Email|Transactional email service with SPF, DKIM and<br>DMARC|Retry; record bounce|
|Object storage|S3-compatible, private|Upload fails clearly; user<br>retries|



31 / 38 

|Integration|Choice|If it fails|
|---|---|---|
|Malware scan|ClamAV in own container|File stays quarantined|
|Maps|Plain outbound link, no API key|Text address|
|Fiscal (FBR)|Licensed integrator or PRAL behind an adapter|Queue and resend; receipt<br>marked pending|
|Error monitoring|Hosted or self-hosted, with personal data<br>scrubbed|No effect on users|



The <u>draft FBR rules</u> expect real-time transmission, an FBR invoice number and QR code, and offline invoices uploaded within 24 hours. The adapter must meet the final rules in force when enabled. 

### 11.5 Logging 

Structured logs carry time, level, request ID, account ID, branch, endpoint, status and duration, never patient details. Audit events are separate from technical logs. 

## 12. User interface requirements 

|Area|Main screens|
|---|---|
|Public|Home, branches, doctors, services and tests,<br>booking, sign-in|
|Patient|My appointments, payments and proofs, reports,<br>prescriptions, family, profile|
|Reception|Patient search and registration, calendar, check-in,<br>queue|
|Doctor|My queue, patient timeline, encounter, orders,<br>prescription|
|Nurse|Triage list and vitals|
|Cashier|Shift, proof worklist, invoice and payment, refunds|
|Lab|Collection, manifests, result entry, verification|
|Pharmacy|Dispensing, counter sale, stock, receipts, transfers|
|Manager and Admin|Dashboard, rosters, approvals, staff, prices, settings,<br>reports, audit|



- Works from 360 px to desktop; public and patient pages are designed for phones first. 

- Meets WCAG 2.2 AA: keyboard use, contrast, labels, and errors not shown by colour alone. 

32 / 38 

- Every staff screen shows the signed-in user and active branch; patient screens show name, MRN, age and allergies. 

- Every list and form has loading, empty, error and success states. 

- Irreversible actions ask for confirmation and state the effect. 

- Forms keep entered data after an error or session lock. 

- Front-desk and pharmacy tasks can be done by keyboard and barcode scanner. 

- Dates show as 23 Dec 2026, money as PKR 1,500. 

Design deliverables before each release: user flows, wireframes, a small component library and a clickable prototype tested with the roles concerned. 

## 13. Deployment, backup and operations 

### 13.1 Environments 

|Environment|Purpose|Data|
|---|---|---|
|Local|Development, using Docker Compose|Invented|
|Staging|Testing and user acceptance, same shape as<br>production|Invented|
|Production|Live service|Real|
|Demo|Portfolio showcase|Invented; no real messages<br>sent|



### 13.2 Production baseline 

- A reverse proxy, at least one API, web, worker and scheduler container, and ClamAV, on a cloud virtual machine. Run exactly one scheduler. 

- Managed MySQL with point-in-time recovery; Redis with persistence; private object storage with versioning. 

- A second application server behind a load balancer is added when load tests or uptime results call for it. 

### 13.3 Delivery pipeline 

1. Every change goes through a pull request with lint, type checks, tests and security scans. 

2. A merge builds versioned images and deploys to staging. 

3. Production release is a manual approval, taken after a backup, outside branch hours. 

4. Database changes add first and remove later, so the previous version still runs. Each release has a rollback or forward-fix plan. 

33 / 38 

### 13.4 Backup and recovery 

|Item|Policy|
|---|---|
|Database|Point-in-time recovery for 35 days; monthly copies<br>for 12 months|
|Files|Versioned and copied to a second region|
|Backups|Encrypted, copied to a second region and separate<br>account|
|Keys and configuration|Stored separately from data, with recovery steps|
|Restore drill|Monthly, measured against NFR-06 and recorded|



### 13.5 Monitoring and support 

- Alerts for downtime, error rate, slow requests, queue backlog, failed backups, disk space, SMS cost and fiscal failures. 

- Named on-call person, with a runbook for each alert. 

- Severity 1 (service down or data exposed): respond in 1 hour. Severity 2 (a workflow blocked): 4 working hours. Others: next release. 

## 14. Testing and acceptance 

|Level|Covers|When|
|---|---|---|
|Unit|Business rules, calculations, transitions|Every change|
|Integration|API with real MySQL and Redis|Every change|
|Authorization|Every endpoint against wrong role, branch and<br>patient|Every change|
|Concurrency|Slot booking, payments, numbering, stock|Every change to those areas|
|End to end|Main workflows in supported browsers|Every release|
|Load|NFR-01 to NFR-03|Before pilot and major<br>releases|
|Security|ASVS review and penetration test|Before real data, then yearly|
|Recovery|Full restore|Before pilot, then monthly|
|User acceptance|Real roles on staging|Every release|



34 / 38 

### Acceptance criteria 

|ID|Passes when|Rel|
|---|---|---|
|AC-01|100 simultaneous attempts on one slot produce<br>exactly one booking.|R1|
|AC-02|No user can read, change, search or export outside<br>their scope.|All|
|AC-03|A patient can upload proof but has no path to create<br>a payment or mark paid.|R1|
|AC-04|Accepting a proof creates one payment and<br>allocation, even if submitted twice.|R1|
|AC-05|Each cancellation row in 4.3 produces the stated<br>money result.|R1|
|AC-06|Part payments, credit, refunds and reversals<br>reconcile to the rupee with invoices and shifts.|R1|
|AC-07|Hold expiry, unreviewed proof and no-show jobs<br>behave as specified, and safely when run twice.|R1|
|AC-08|Merge then unmerge restores both histories.|R1|
|AC-09|A signed note cannot be overwritten; break-glass<br>appears in the review queue.|R2|
|AC-10|Allergy and interaction warnings appear and<br>overrides store a reason.|R2|
|AC-11|The same user cannot enter and verify a result;<br>unacknowledged critical results escalate.|R2|
|AC-12|Concurrent dispensing never makes stock negative,<br>sells expired stock or exceeds retail price.|R3|
|AC-13|Short and damaged transfers leave a balanced<br>ledger.|R3|
|AC-14|Infected or unscanned files cannot be opened.|R0|
|AC-15|Audit entries cannot be edited by the application<br>and tampering is detected.|R0|
|AC-16|Reports equal ledger totals and exports open<br>correctly.|R1–R4|



35 / 38 

|ID|Passes when|Rel|
|---|---|---|
|AC-17|Performance, restore time and recovery point meet<br>section 8.|Pilot|



**Definition of done:** reviewed code, passing tests, migration tested on a copy, API and user documentation updated, audit and alerts in place, and acceptance by the product owner. 

## 15. Delivery plan and maintenance 

### 15.1 Lifecycle 

|Phase|Output|Exit gate|
|---|---|---|
|1. Requirements|This document|Product owner approval|
|2. Architecture and<br>data|ERD, migrations plan, API contract, access<br>matrix, threat model|Design review|
|3. UI/UX|Flows, wireframes, prototype|Role-based walkthrough|
|4. Build|Releases R0 to R4|Definition of done per<br>release|
|5. Integration and<br>acceptance|Staging tests, data import rehearsal|Acceptance criteria pass|
|6. Security and<br>performance|Assessment, load test, restore drill|No open high-risk finding|
|7. Production|One-branch pilot for at least 2 weeks, then<br>branch by branch|Go-live checklist|
|8. Operate|Monitoring, support, patching, changes|Ongoing|



Phases 2 to 6 repeat for each release. 

### 15.2 Releases 

|Release|Contents|Usable result|
|---|---|---|
|R0 Foundation|Setup, pipeline, identity, roles, branches,<br>audit, files, backups|Secure base|
|R1 Front desk and money|Website, patients, scheduling, queue, billing,<br>proofs, refunds, shifts, messages|Branch can book and<br>collect|
|R2 Clinical and lab|Records, medicine catalog, prescriptions,<br>laboratory|Branch can treat and<br>test|



36 / 38 

|Release|Contents|Usable result|
|---|---|---|
|R3 Pharmacy|Suppliers, stock, dispensing, sales, transfers|Branch can dispense|
|R4 Management|Dashboards, full export, tuning|Organization-wide<br>oversight|



For a portfolio demonstration, R0, R1 and R2 already show the hardest problems. For a small team, do not start a release until the previous one passes its gate. 

### 15.3 Go-live checklist (real patients) 

- Tax adviser’s written decision on FBR and provincial sales tax; integration live if required. 

- Legal review of privacy, consent wording, retention and hosting location. 

- Branch healthcare registration, pharmacy drug licence and controlled-medicine rules confirmed. 

- Medical Director approval of test ranges, critical limits, interaction list and alert wording. 

- SMS sender registered; payment accounts configured. 

- Prices, rosters, staff, patients and stock imported and checked. 

- Staff trained; paper fallback printed; on-call named. 

### 15.4 Maintenance and future growth 

- Security patches monthly; critical ones within 72 hours. Dependencies and supported versions reviewed quarterly. 

- Changes need an impact note on requirements, data, API and tests. 

- Scale in this order: indexes and queries, more application instances, larger database, read replica for reports. 

- Later candidates, each needing its own approval: Urdu interface, WhatsApp, payment gateway, insurance panels, home sampling, FHIR API and clinician-reviewed AI drafting. 

### 15.5 Main risks 

|Risk|Response|
|---|---|
|Scope larger than the team|Release gates; R1 first; no additions without a<br>change request|
|Tax or privacy rules change|Adapters, settings and portable hosting|
|Wrong clinical master data|Named clinical approver and versioned lists|
|Payment proof fraud|Statement check, unique reference, audit|
|Poor adoption|Pilot, training and fast support|



### Sources 

- <u>ICD-11 licence, WHO</u> 

- <u>FBR SRO 288(I)/2026</u> 

37 / 38 

- <u>Data protecton in Pakistan, Chambers 2026i</u> 

- <u>Minimum standards for clinics, KP Health Care Commission</u> 

- <u>AWS UAE region status, Hiymah</u> (a disaster-recovery consultancy) 

38 / 38 

