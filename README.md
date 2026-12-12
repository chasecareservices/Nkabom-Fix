# Nkabom Fix — Closed-Loop Neighborhood Fix System

A zero-app civic-response system: residents report local problems (web form, steward, or messaging),
and every report is routed, tracked, escalated, and verified until closure.

```text
Report → classify → merge duplicates → assign owner → set deadline → act → verify → notify resident → analyze
```

Project context lives in [`docs/`](docs/). The build plan and open decisions are in
[`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md).

## Repository layout

| Folder | What it is |
|---|---|
| `backend/` | Python API: FastAPI + SQLAlchemy. SQLite by default, PostgreSQL via `DATABASE_URL`. |
| `frontend/` | React (Vite) app: resident form, tracking, public status, messaging demo, staff console. |
| `docs/` | Project brief, requirements, architecture, pilot operations plan, build plan. |

## Run it locally

Needs Python 3.11+ and Node 20+.

**Backend** (http://localhost:8000, API docs at http://localhost:8000/docs):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

On first start it creates the tables and seeds a placeholder pilot zone, categories, organizations,
SLA policies and demo accounts.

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
- **Notifications**: templated messages into an outbox with a mock provider (staff page: *Messages*).
- **Dashboard**: pilot scorecard metrics, filters, anonymized CSV export.
- **Public view**: anonymized issues (category, rounded location, status, date); sensitive categories excluded.
- **Privacy & security**: reporter contacts encrypted at rest and only revealed through an audit-logged
  coordinator endpoint; role-based access enforced on the server; upload type/size/signature checks;
  rate limits on public endpoints.

## Pilot setup (Settings page)

Coordinators and admins configure the pilot from **Settings** in the staff console, with no code changes:

- **Zones**: name, code, population, boundary as a GeoJSON polygon (draw it at geojson.io and paste the geometry).
- **Categories**: severity, usual responder, Track B eligibility, and whether it is *sensitive* (hidden from the public page).
- **Organizations**: departments, utilities, operators, facilities, zone repair teams.
- **SLA policies**: deadline per category and organization type, reminder timing, oversight escalation.
- **Messages**: wording of every notification; only known `{placeholders}` are accepted.
- **Users** and **Audit log** (admin only).

Things are deactivated rather than deleted, so ticket history stays intact. Every change is audit-logged.

## Configuration

See [`backend/.env.example`](backend/.env.example). Set `JWT_SECRET` and `CONTACT_ENCRYPTION_KEY`
before any shared deployment.
