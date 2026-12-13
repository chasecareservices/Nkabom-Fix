# Build plan

Status of the first milestone from `00_README.md`, plus decisions that still need an owner.

## Architecture as built

A modular monolith (per `03_TECHNICAL_ARCHITECTURE.md`):

| Component | Location |
|---|---|
| Channel adapters (web, steward, mock messaging) | `backend/app/routers/intake.py`, `backend/app/adapters/messaging.py` |
| Ticket service (intake, status machine, assignment, SLA, verification, merge, escalation) | `backend/app/services/tickets.py` |
| Triage service (zone lookup, duplicates, priority) | `backend/app/services/triage.py` |
| Notification service (templates, provider interface, outbox) | `backend/app/services/notifications.py` |
| Reporting service | `backend/app/services/metrics.py` |
| Public read model (strict field allow-list) | `backend/app/routers/reporting_public.py` |
| Admin dashboard + intake UI | `frontend/src/pages/` |

Choices made for the pilot (revisit as noted):

- **Database**: SQLite by default, PostgreSQL via `DATABASE_URL`. Coordinates are stored as lat/lng and
  distance is computed in Python (haversine) — fine for one zone. Move to PostGIS when expanding.
- **Schema management**: Alembic migrations (`backend/migrations/`), applied on start.
- **Auth**: built-in staff accounts (PBKDF2 password hashes, JWT). Residents need no account.
- **File storage**: local disk (`UPLOAD_DIR`). Swap for private object storage in deployment.
- **Background jobs**: in-process loop for SLA checks. Use a real scheduler/queue when running >1 worker.
- **Rate limiting**: in-memory, single process.
- **First-response time** is measured as ticket creation → responder accepts.

## Milestone 1 checklist

- [x] Mock messaging intake flow (WhatsApp/USSD simulation)
- [x] Steward web form
- [x] Ticket creation and status tracking
- [x] Duplicate detection using location and category
- [x] Assignment to an institution or zone team
- [x] SLA countdown and overdue escalation
- [x] Resident confirmation messages (mock provider)
- [x] Administrator dashboard
- [x] Basic anonymized public status view

## Next sprint candidates

1. ~~Alembic migrations; PostgreSQL in CI.~~ Done in sprint 3.
2. ~~Admin screens to configure zones, categories, SLA policies, organizations, users and message templates.~~
   Done in sprint 2 (Settings page). `seed.py` now only provides demo starting data.
3. ~~Real WhatsApp adapter (webhook → `handle_message`)~~ Done in sprint 5 (WhatsApp Cloud API). Still to do:
   ~~photos over WhatsApp~~ (done in sprint 7: up to 3 per report, and a caption can be the description);
   voice notes; USSD/SMS if needed.
4. ~~Multi-language messages~~ Done in sprint 5 with Google Cloud Translation: inbound text goes to English,
   replies go back in the resident's language. The website has a Translate menu.
10. ~~Fixers told about new jobs; reminders and escalations sent~~ Done in sprint 6: staff alerts by WhatsApp
    (number set per user in Settings). The assign form pre-selects each category's usual fixer.
    ~~Next: fixers reply ACCEPT / DONE on WhatsApp instead of signing in.~~ Done in sprint 7: JOBS, ACCEPT,
    DECLINE, START, INFO and DONE, with evidence photos sent on WhatsApp.
9. Hosting on Vercel + Supabase. Done in sprint 5 (`docs/VERCEL_SUPABASE.md`); not yet run against the live services.
5. ~~Audit log view~~ (done, admin only); data export in JSON.
6. ~~Map view of tickets.~~ Done in sprint 4 (Leaflet + OpenStreetMap tiles). OpenStreetMap's public tile
   server suits pilot-scale use with attribution; switch to a paid or self-hosted tile provider if usage grows.
7. ~~Deployment setup (HTTPS, backups and a tested restore).~~ Done in sprint 3 (`docs/DEPLOYMENT.md`);
   still needs a chosen host and a real domain.
8. ~~Resident satisfaction prompt after closure~~ and ~~weekly anonymized public summary~~. Done in sprint 4.

## Decisions still open (from the brief)

These need an answer from the project team; current placeholders are in brackets.

| Decision | Placeholder in code |
|---|---|
| Hosting environment | **Decided:** Vercel + Supabase (`docs/VERCEL_SUPABASE.md`); Docker remains an option |
| Authentication provider | Built-in email + password |
| Geospatial database | Not required; PostGIS optional later |
| File-storage provider | **Decided:** Supabase Storage (private bucket); local disk for Docker/dev |
| Messaging providers and countries of operation | **Decided:** WhatsApp Cloud API. Local numbers use `DEFAULT_COUNTRY_CODE` (233, Ghana) |
| Required languages | **Decided:** English for staff; Google Translate for residents. Pilot language list still to confirm |
| Data retention period | Not enforced yet |
| Who can access reporter contact information | Coordinators and admins, audit-logged |
| Payments or recorded micro-fix budget only | Recorded budget only; no payments |
| Zones | Done: Greater Accra, Rest of Ghana and Rest of Africa (Natural Earth boundaries). A report goes to the smallest zone that contains it. Split into smaller zones under Settings → Zones if needed |
| Real SLA hours per category/partner | Placeholders — set them under Settings → SLA policies |
| Which categories are sensitive (hidden from public) | None marked yet — Settings → Categories |
| Who may change configuration | Coordinators and admins; user accounts and the audit log are admin-only |

## Project documents

- `05_DATA_PRIVACY_AND_SAFETY.md`: written in sprint 7 from what the software actually does. It lists the
  decisions and gaps to close before real residents use the system: automatic deletion, narrower steward and
  oversight access, a `STOP` reply, and data-protection registration.
- `06_BUSINESS_MODEL_AND_IMPACT.md`: written in sprint 7. Prices and costs are blanks to fill in from quotes
  and pilot results.
- `partners/`: a one-page partner brief and a letter of intent template.
- `08_HCI_REVIEW.md`: an accessibility and usability review against the IT-421 HCI course (Nielsen,
  Shneiderman, Norman, WCAG 2.2 AA, mobile and low-bandwidth design), the fixes made, and a usability test plan
  for the pilot.
- `07_CLAUDE_KICKOFF_PROMPT.md` was never provided and is no longer needed: the build plan replaced it.
