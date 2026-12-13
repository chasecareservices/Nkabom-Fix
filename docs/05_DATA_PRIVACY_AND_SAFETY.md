# Data privacy and safety

This document says what personal data Nkabom Fix collects, who can see it, where it goes, how long it is
kept, and how people are kept safe. It describes **what the software does today**, so the pilot team can
explain it honestly to residents, partners and regulators. Items marked **Decision** need an answer from
the project team before the pilot starts. Items marked **To build** are not in the software yet.

> This is a working document written by the project team, not legal advice. Before the pilot, ask a
> lawyer or the Data Protection Commission to confirm the legal points in section 9.

## 1. Principles

1. **Collect only what is needed** to fix the problem and tell the resident about it.
2. **Private by default.** Nothing that identifies a resident is ever public.
3. **Contact details only with consent**, and only used for updates about that report.
4. **Least access.** Each role sees only what its job needs, and the server enforces it.
5. **Every sensitive access is recorded** in the audit log.
6. **No accusations.** The public page shows problems and progress, never people.

## 2. What we collect

| Data | From | Why | Stored as |
|---|---|---|---|
| Problem type, description, location, photos | Resident or steward | To find and fix the problem | Plain text; photos in private storage |
| Phone number (WhatsApp, or entered on the web form) | Resident | To send updates, if they agree | **Encrypted** (Fernet). A one-way keyed hash is kept so repeat reports from one number can be counted without storing the number in the clear |
| Consent to updates (yes / no) | Resident | To respect their choice | Recorded on each report |
| Preferred language | Detected from their messages, or set with `LANG` | To reply in their language | Language code only |
| Rating and comment after a fix | Resident | To measure satisfaction | Linked to the ticket, not to a name |
| Staff name, login, WhatsApp alert number, role, organisation | Admin | To sign in, assign jobs and send alerts | Password stored only as a hash |
| Fixers' evidence photos and notes | Fixer | To prove the work was done | Private storage, linked to the job |
| Audit log | The system | Accountability | Who did what, when |
| "Affects me too" taps | Anyone on the public status page | To see how many people a problem affects, and raise its priority a little | One row per device per problem: a keyed hash (HMAC) of a random code kept in the browser. No name, number or IP address |
| Reports waiting for signal | Resident's own phone | So a report made without signal is not lost | In the browser on the phone (IndexedDB) until sent, then removed. A random `client_ref` goes with it so the server stores it only once |

We do **not** collect names of residents, ID numbers, exact home addresses (unless someone types one as
the location), or payment details.

**Steward reports:** the steward is recorded as the person who submitted the report. The steward records
whether the resident agreed to be contacted, and their number only if they agreed.

## 3. Who can see what

Enforced by the server on every request, not just hidden in the website.

| Role | Can see | Cannot see |
|---|---|---|
| **Public** (no sign-in) | Problem type, location rounded to about 110 m (`PUBLIC_LOCATION_DECIMALS=3`), status, date, weekly totals. Sensitive problem types are left out completely | Descriptions, photos, landmarks, tracking IDs, any contact detail |
| **Resident** | Their own report's status, using the private tracking ID | Anyone else's reports |
| **Steward** | Only the reports they submitted for residents | Other reports; resident phone numbers |
| **Fixer (responder)** | Jobs assigned to their own organisation: description, location, photos, history | Other organisations' jobs, resident phone numbers, the dashboard |
| **Verifier** | All jobs, with evidence (they need the history to check a fix) | Resident phone numbers |
| **Coordinator** | All jobs. A resident's phone number **only by pressing "reveal"**, which is written to the audit log | — |
| **Oversight** | Dashboard, anonymised CSV export, and each job's problem type, area (rounded to about 110 m), status, team, deadline, history and the fixer's evidence photos, so they can follow escalations | What residents wrote (descriptions, landmarks, rating comments), residents' photos, exact locations, phone numbers. Search only matches tracking IDs |
| **Admin** | Users, settings, audit log | Phone numbers are still only revealed through the audited route |

Tracking IDs are random (about a trillion combinations) and never listed publicly, so nobody can guess
their way into someone else's report.

## 4. Where data goes (outside services)

| Service | What it receives | Why |
|---|---|---|
| **Supabase** (database and file storage) | Everything above | Hosting. Row-level security is switched on for every table, and the file bucket is private |
| **Vercel** | Web requests | Hosts the website and API |
| **Meta – WhatsApp Cloud API** | Messages to and from residents and staff, phone numbers, photos sent on WhatsApp | Delivering messages |
| **Google Cloud Translation** | The **text** of residents' messages and replies that are not in English | Translation. Phone numbers are not sent; message text could contain personal details if a resident types them |
| **OpenStreetMap tile servers** | Map areas viewed by staff (not resident data) | Map backgrounds |

**Decision:** confirm the data-processing terms of each provider and in which countries they store data.
Residents should be told in plain words that WhatsApp (Meta) and Google handle their messages (see section 7).

## 5. How long data is kept

**To build:** nothing is deleted automatically today. Proposed rules for the pilot:

| Data | Keep for | Then |
|---|---|---|
| Resident phone numbers | 90 days after the ticket closes | Delete the encrypted number; keep the report |
| Photos from residents | 1 year after closure | Delete |
| Evidence photos from fixers | 2 years (needed for disputes and audits) | Delete |
| WhatsApp conversation state (half-finished reports, photos never submitted) | 7 days of inactivity | Delete, including stored photos |
| Tickets, anonymised statistics | Kept | Already contain no personal details |
| Audit log | 2 years | Delete |
| Staff accounts | While active, then deactivated | Deactivated, not deleted, so job history stays intact |

**Decision:** agree these periods with the institutional partner. After that, a scheduled job can enforce them.

## 6. Security in place

- Phone numbers encrypted at rest; the key is kept only in the server's settings.
- Passwords hashed; production refuses to start with weak secrets or without PostgreSQL.
- Role checks on every API request; fixers only reach their own organisation's jobs.
- WhatsApp messages are accepted only with a valid signature from Meta; each message is handled once.
- Uploaded files are checked for type, size and real content (not just the file name), on the website and on WhatsApp.
- Rate limits on public pages, forms and sign-in.
- Backups and a tested restore (`docs/DEPLOYMENT.md`).

**To build:** automatic deletion (section 5); locking an account after repeated failed sign-ins (today sign-in is only rate-limited per address); and
two-step sign-in for admins.

## 7. Telling residents (consent wording)

Short wording to use on the web form, in the WhatsApp menu and by stewards (translate for the pilot languages):

> **Nkabom Fix** records your report so the right team can fix the problem. If you agree, we will send updates
> to this number. We never publish your name or number. The public page shows only the type of problem, its
> rough area and whether it is fixed. Messages pass through WhatsApp and, if not in English, Google Translate.
> You can reply STOP at any time to stop updates. Questions: [pilot contact].

Replying `STOP` (or `UNSUBSCRIBE`) on WhatsApp **deletes the resident's number from all their reports** and
ends updates. Their reports stay open, and `STATUS`, `RATE` and `REOPEN` still work from that number.
**To build:** the same option on the website tracking page, for residents who reported by web form and
have no WhatsApp.

## 8. Safety and safeguarding

- **Sensitive problems.** Problem types marked *sensitive* in Settings never appear on the public page.
  **Decision:** which types are sensitive (for example, anything at a school or clinic involving people, or
  near someone's home).
- **No public blame.** The public page and weekly summary show problems and progress, not named people.
  Organisation-level performance goes to oversight, not the public page, unless partners agree.
- **Unsafe situations.** Nkabom Fix is **not an emergency service**. Exposed live wires, fire, flooding with
  danger to life, or violence must go to the emergency services. Coordinators should be trained to spot these
  and phone the right authority straight away. **To build:** an automatic "this may be an emergency" reply for
  certain words.
- **Stewards and fixers.** Stewards should never pressure a resident to report, or report on someone's behalf
  without their agreement. Fixers work in public spaces only; private jobs are outside the free public service.
- **Abuse of the system.** False or abusive reports can be rejected with a reason. Repeated abuse from one
  number can be spotted through the reporter hash without revealing the number.
- **Complaints about the process** go to the oversight partner (pilot operations plan).

## 9. Legal points to confirm before launch

For a pilot in Ghana (other countries will differ):

1. **Data Protection Act, 2012 (Act 843).** Check whether the operating organisation must **register with the
   Data Protection Commission** as a data controller, and do so before collecting real data.
2. **Who is the data controller:** the organisation running Nkabom Fix, the assembly, or both? Put it in the
   partner agreement.
3. **Data stored outside Ghana** (Supabase, Meta, Google). Confirm this is allowed and how it must be described.
4. **Photos of people.** Ask fixers and residents to photograph the problem, not people's faces.
5. **Records the assembly may need to keep** under public-records rules.

## 10. Checklist before real residents use it

- [ ] Data protection registration done, or confirmed not needed
- [ ] Data controller named in the partner agreement
- [ ] Sensitive problem types marked in Settings
- [ ] Retention periods agreed, and automatic deletion built
- [ ] Consent wording translated and shown on the web form, the WhatsApp menu and the steward script
- [x] `STOP` reply built (WhatsApp)
- [ ] Coordinators trained on emergencies and on the audited "reveal phone number" button
- [ ] Only the people who need it have coordinator or admin accounts
- [x] Steward and oversight access narrowed (section 3)
- [ ] Backup and restore tested on the live system
