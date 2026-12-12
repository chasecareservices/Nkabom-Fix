# Technical architecture

## Architecture objective

Build a modular pilot system that can start with web forms and simulated messages, then add WhatsApp and USSD adapters without rewriting the core ticket workflow.

## Recommended logical components

### 1. Resident and steward intake

A mobile-first web interface for the pilot. The intake service should expose an internal API that accepts the same normalized report object regardless of channel.

### 2. Channel adapters

Adapters translate external messages into normalized intake events.

- Web form adapter.
- Steward form adapter.
- WhatsApp adapter.
- USSD/SMS adapter.

The first sprint may use mocked adapters. External credentials and provider-specific implementation should be added only after the core workflow is stable.

### 3. Ticket service

Owns ticket creation, status changes, assignments, comments, attachments, SLA calculations, and audit history.

### 4. Triage service

Owns category validation, duplicate candidates, priority calculation, routing rules, and manual overrides.

### 5. Notification service

Sends confirmations, status updates, SLA reminders, escalation alerts, and closure notifications. It should support templates and channel preferences.

### 6. Admin dashboard

Used by coordinators, responders, verifiers, and oversight users. It should show queues, maps or approximate locations, filters, ticket details, and performance metrics.

### 7. Public status view

Displays anonymized, non-sensitive issue statuses. It must use a separate read model or strict field filtering.

### 8. Reporting service

Calculates operational metrics and exports. It should avoid exposing personal data in aggregate reports.

## Suggested pilot stack

Claude may choose a different stack after reviewing the environment, but the pilot should favor simplicity:

- Front end: responsive React or Next.js application.
- API: TypeScript service or another strongly typed backend.
- Database: PostgreSQL with geospatial support if available.
- File storage: private object storage for evidence and images.
- Background jobs: a simple queue for notifications and escalation checks.
- Authentication: email or organization login for staff; no resident account required for the first pilot.
- Deployment: managed hosting suitable for a pilot, with environment variables for provider credentials.

Do not overbuild microservices for the first release. A modular monolith is acceptable if its boundaries are clear.

## Core data model

### User

- `id`
- `role`
- `organization_id`
- `name`
- `phone_or_email`
- `status`
- `created_at`

### Organization

- `id`
- `name`
- `type`
- `contact_details`
- `active`

### Zone

- `id`
- `name`
- `code`
- `population_estimate`
- `boundary_geometry`
- `active`

### Ticket

- `id`
- `public_tracking_id`
- `category_id`
- `description`
- `location_geometry`
- `approximate_public_location`
- `zone_id`
- `source_channel`
- `reporter_contact_reference`
- `privacy_level`
- `status`
- `priority_score`
- `priority_reason`
- `resolution_track`
- `assigned_organization_id`
- `assigned_team_id`
- `sla_due_at`
- `created_at`
- `updated_at`
- `closed_at`

### Report

A ticket can have multiple reports attached to it.

- `id`
- `ticket_id`
- `source_channel`
- `description`
- `location_geometry`
- `reporter_reference`
- `consent_status`
- `created_at`

### Ticket event

- `id`
- `ticket_id`
- `actor_id`
- `event_type`
- `from_status`
- `to_status`
- `note`
- `created_at`

### Attachment

- `id`
- `ticket_id`
- `storage_key`
- `type`
- `visibility`
- `uploaded_by`
- `created_at`

### SLA policy

- `id`
- `category_id`
- `organization_type`
- `duration_hours`
- `escalation_rules`

### Micro-fix project

- `id`
- `ticket_id`
- `zone_id`
- `owner_team_id`
- `budget_cap`
- `funding_source`
- `verification_requirements`
- `status`

## Core API capabilities

- `POST /reports`
- `GET /tickets`
- `GET /tickets/:id`
- `PATCH /tickets/:id`
- `POST /tickets/:id/assign`
- `POST /tickets/:id/attachments`
- `POST /tickets/:id/confirmations`
- `POST /tickets/:id/verify-closure`
- `GET /tickets/:id/history`
- `GET /triage/duplicates`
- `POST /triage/merge`
- `GET /metrics/summary`
- `GET /public/issues`

Use authorization middleware on every staff endpoint. Do not rely on front-end hiding for access control.

## Duplicate algorithm for the pilot

1. Find active tickets in the same category.
2. Filter by distance, initially 50 meters.
3. Rank candidates by distance and text similarity.
4. Present the top candidates to a coordinator.
5. Allow the coordinator to attach the new report, create a new ticket, or mark it as unrelated.
6. Preserve the original report as an independent record.

Start with explainable rules. Add machine-learning assistance only after the pilot produces labeled examples.

## Security requirements

- Use HTTPS.
- Hash or encrypt authentication secrets.
- Encrypt private contact data at rest where supported.
- Separate public and private fields.
- Use role-based access control.
- Log access to private reporter information.
- Restrict file types and sizes.
- Scan uploads where possible.
- Rate-limit public intake endpoints.
- Prevent enumeration of tracking IDs.
- Create backups and test restoration.
- Store secrets in environment variables or a secret manager.

## Build order

1. Database schema and seed data.
2. Ticket creation and status history.
3. Staff authentication and roles.
4. Resident and steward forms.
5. Coordinator queue and ticket detail page.
6. Assignment and SLA countdown.
7. Responder workflow.
8. Closure verification.
9. Notifications using a mock provider.
10. Duplicate candidates and confirmation counts.
11. Metrics dashboard.
12. Public anonymized status view.
13. WhatsApp adapter.
14. USSD/SMS adapter.

## Technical decisions Claude must confirm before coding

- Hosting environment.
- Authentication provider.
- Whether geospatial database support is available.
- File-storage provider.
- Messaging providers and countries of operation.
- Required languages.
- Data retention period.
- Who can access reporter contact information.
- Whether the pilot needs payments or only a recorded micro-fix budget.
