# Nkabom Fix — Closed-Loop Neighborhood Fix System

A zero-app civic-response system: residents report local problems (web form, steward, or messaging),
and every report is routed, tracked, escalated, and verified until closure.

```text
Report → classify → merge duplicates → assign owner → set deadline → act → verify → notify resident → analyze
```

Project context lives in [`docs/`](docs/). The build plan and open decisions are in
[`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md). The paid **Hire a fixer** lane (residents pay approved local
tradespeople for private jobs) is described in [`docs/HIRE_A_FIXER.md`](docs/HIRE_A_FIXER.md).
Flyers and a promo video for launching it are in [`marketing/`](marketing/).

## Repository layout

| Folder | What it is |
|---|---|
| `backend/` | Python API: FastAPI + SQLAlchemy. SQLite by default, PostgreSQL via `DATABASE_URL`. |
| `frontend/` | React (Vite) app: resident form, tracking, public status, messaging demo, staff console. |
| `docs/` | Project brief, requirements, architecture, pilot operations plan, build plan, deployment guide. |
| `scripts/` | Backup and restore. |
| `marketing/` | Print flyers, social posts and the promo video, plus the pages they are built from. |

## Run it locally

Needs Python 3.11+ and Node 20+.

**Backend** (http://localhost:8000, API docs at http://localhost:8000/docs):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

On first start it applies the database migrations and seeds a placeholder pilot zone, categories,
organizations, SLA policies and demo accounts (development mode only).

**Frontend** (http://localhost:5173, proxies `/api` to the backend):

```bash
cd frontend
npm install
npm run dev
```

**Tests:**

```bash
cd backend && python -m pytest
```

To run them against PostgreSQL, set `TEST_DATABASE_URL=postgresql+psycopg://user:pass@host/dbname`.
GitHub Actions runs the backend tests on SQLite and PostgreSQL, lints and builds the frontend, and builds
the Docker images on every pull request.

**Database changes:** after changing `backend/app/models.py`, create a migration and commit it:

```bash
cd backend && alembic revision --autogenerate -m "describe the change"
```

A test fails if the models and migrations drift apart.

## Deploy

- **Chosen pilot setup:** [`docs/VERCEL_SUPABASE.md`](docs/VERCEL_SUPABASE.md). Vercel hosts the website and API; Supabase provides Postgres and private file storage. Residents report over WhatsApp through the Cloud API, and Google Translate handles languages.
- **Alternative:** [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). Docker Compose on any server, with PostgreSQL, automatic HTTPS, first-admin setup and backup/restore scripts.

### Demo accounts (development only)

Password for all: `pilot123`

| Account | Role |
|---|---|
| `coordinator@pilot.local` | Coordinator: triage, assign, merge, verify, dashboard |
| `steward@pilot.local` | Neighborhood steward: proxy reports |
| `water@pilot.local`, `works@pilot.local`, `waste@pilot.local`, `facility@pilot.local` | Institutional responders (Track A) |
| `team@pilot.local` | Zone repair team lead (Track B) |
| `verifier@pilot.local` | Independent closure verifier |
| `oversight@pilot.local` | Oversight: aggregate metrics, read-only |
| `admin@pilot.local` | Administrator |

Test coordinates inside the placeholder zone: `5.5600, -0.2000`.

## What works today (sprint 1)

- **Intake**: resident web form (photo, geolocation or landmark, optional contact with consent),
  steward proxy form, and a menu-driven mock messaging channel (WhatsApp/USSD/SMS simulation at `/chat`).
  On real WhatsApp, residents can also send up to 3 photos with a report (a photo can start a report, and its
  caption can be the description). Voice notes are not supported yet.
  All channels produce one normalized report, so real providers plug in without touching ticket logic.
- **Tickets**: non-guessable tracking IDs (`NKF-XXXXXXXX`), the 10 required statuses, full event history,
  internal notes, attachments, role-checked status transitions.
- **Duplicates**: same category + within 50 m (configurable), ranked by distance and text similarity.
  Within 15 m auto-attaches as a confirmation; 15–50 m flags for coordinator review (merge / keep separate).
- **Priority**: `P = αU + βS + γC`, with inputs shown and manual override with reason.
- **SLA & escalation**: SLA per category and organization type; reminder before the deadline, coordinator
  escalation when overdue, oversight escalation after a configurable delay (background job + manual trigger).
- **Responder workflow**: accept, decline (back to triage), request information, progress, resolve —
  resolving requires a note and evidence upload.
- **Verification**: a different person from the resolver accepts, requests more evidence, or reopens.
  Residents can ask to reopen a closed ticket from the tracking page or by replying `REOPEN <ID>`.
- **Track B micro-fix**: budget cap, funding source, evidence requirements; cost over cap is refused;
  funds marked released only after verification.
- **Notifications**: every message is kept in an outbox (staff page: *Messages*). Residents get updates on
  WhatsApp when it is configured; fixers, coordinators and oversight get job alerts, reminders and escalations
  on WhatsApp. Without WhatsApp settings, messages stay in the outbox (mock provider).
- **Fixers reply on WhatsApp** instead of signing in: `JOBS`, `ACCEPT <ID>`, `DECLINE <ID> <reason>`,
  `START <ID>`, `INFO <ID> <question>`, `DONE <ID>`. A photo with the job ID as caption is saved as evidence;
  a photo captioned `DONE <ID>` also marks the job done. Only numbers set for active responders and coordinators
  in *Settings → Users* can do this, and only on their own team's jobs; every change is recorded in the job
  history as made by that person via WhatsApp. Other numbers get the normal resident menu.
- **Dashboard**: pilot scorecard metrics, filters, anonymized CSV export.
- **Map view** of the ticket queue (same filters): dots coloured by urgency (overdue, due soon, needs triage,
  in progress, awaiting verification, closed), sized by number of reports, with zone boundaries. Street
  tiles come from OpenStreetMap; the map code loads only when opened.
- **Public view**: anonymized issues (category, rounded location, status, date) and a weekly summary
  (reported, fixed, still open, median days to fix, resident rating); sensitive categories excluded.
  Tracking IDs are never listed publicly: they are the reporter's private key for status, reopening and rating.
- **Resident satisfaction**: after verified closure, residents rate the fix 1–5 on the tracking page or by
  replying `RATE <ID> <1-5>`; the dashboard shows average rating, % satisfied and response rate.
- **Privacy & security**: reporter contacts encrypted at rest and only revealed through an audit-logged
  coordinator endpoint; stewards see only the reports they submitted; oversight sees problem type, area and
  progress but not what residents wrote or their photos; residents can reply `STOP` to erase their number and end
  updates; role-based access enforced on the server; upload type/size/signature checks;
  rate limits on public endpoints.

## Pilot setup (Settings page)

Coordinators and admins configure the pilot from **Settings** in the staff console, with no code changes:

- **Zones**: name, code, population, boundary as a GeoJSON polygon (draw it at geojson.io and paste the geometry).
- **Categories**: severity, usual responder, Track B eligibility, and whether it is *sensitive* (hidden from the public page).
- **Organizations**: departments, utilities, operators, facilities, zone repair teams.
- **SLA policies**: deadline per category and organization type, reminder timing, oversight escalation.
- **Messages**: wording of every notification; only known `{placeholders}` are accepted.
- **Users** and **Audit log** (admin only). Give each fixer, coordinator and oversight person a **WhatsApp number for job alerts**.

Things are deactivated rather than deleted, so ticket history stays intact. Every change is audit-logged.

## Configuration

For local development see [`backend/.env.example`](backend/.env.example); for deployment, the root
[`.env.example`](.env.example). With `APP_ENV=production` the API refuses to start without strong secrets
and PostgreSQL, and never creates demo accounts. For Vercel, see [`.env.vercel.example`](.env.vercel.example).

WhatsApp (`WHATSAPP_*`) and translation (`GOOGLE_TRANSLATE_API_KEY`) are optional. Without them, messages go to the
mock outbox and everything stays in English. The Message demo page always uses the mock channel.
