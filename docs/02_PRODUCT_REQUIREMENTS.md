# Product requirements document

## Product goal

Enable a resident to report a neighborhood problem in under one minute and create a trackable case that reaches the correct resolver.

## MVP user journeys

### Journey 1: resident submits a report

1. Resident chooses a channel.
2. System asks for issue category.
3. Resident provides location, description, and optional photo.
4. System confirms the report and creates a tracking ID.
5. System checks for nearby active duplicates.
6. Resident receives either a new-ticket confirmation or a confirmation that their report was attached to an existing issue.

### Journey 2: steward submits a proxy report

1. Steward signs in to the steward form.
2. Steward selects the zone and category.
3. Steward records the resident’s description and location.
4. Steward optionally records consent and contact preference.
5. System creates the ticket and identifies the steward as the submitter, not necessarily the affected resident.

### Journey 3: coordinator triages a ticket

1. Coordinator reviews new tickets.
2. Coordinator confirms category and location.
3. System displays possible duplicates.
4. Coordinator assigns the ticket to a department, utility, facility, or zone team.
5. Coordinator selects the resolution track.
6. System starts the SLA clock and sends confirmation.

### Journey 4: responder works a ticket

1. Responder sees assigned tickets.
2. Responder accepts, rejects with a reason, requests clarification, or changes status.
3. Responder records an action note.
4. Responder uploads evidence when the work is complete.
5. Ticket enters verification.

### Journey 5: coordinator verifies closure

1. Coordinator reviews the evidence.
2. Coordinator accepts closure, requests more evidence, or reopens the case.
3. System records the decision and timestamp.
4. Resident receives the final status.
5. Ticket contributes to performance metrics.

### Journey 6: oversight user reviews performance

1. Oversight user sees aggregate statistics.
2. User filters by zone, category, responder, status, and date.
3. User sees overdue cases and average closure time.
4. User cannot see private reporter details unless explicitly authorized.

## Functional requirements

### Intake

- Create a ticket from a web form.
- Create a ticket from a steward form.
- Support a messaging adapter so WhatsApp and USSD can be added without changing ticket logic.
- Accept category, free-text description, location, optional image, and optional contact details.
- Generate a unique human-readable tracking ID.
- Record channel and source type.
- Provide confirmation messages.

### Ticket management

- Ticket statuses: New, Needs review, Assigned, Accepted, In progress, Waiting for information, Resolved pending verification, Closed, Reopened, Rejected.
- Store a complete status history.
- Assign a responsible organization and individual or team.
- Store an SLA deadline.
- Record priority and priority explanation.
- Record zone and location.
- Attach photos and documents.
- Add internal notes that are not visible to residents.

### Duplicate detection

- Identify active tickets within a configurable distance, initially 50 meters.
- Compare issue category.
- Show possible matches to coordinators.
- Allow automatic attachment or manual override.
- Count attached reports as confirmations.
- Preserve each report’s source and timestamp.

### Priority scoring

Support a configurable score based on:

```text
P = αU + βS + γC
```

Where `U` is unique confirmations, `S` is severity, and `C` is contextual importance. The system must show the inputs and allow authorized staff to override the score with a reason.

### SLA and escalation

- Configure SLA duration by category and resolver.
- Display countdown or overdue state.
- Notify the assigned responder before and after the deadline.
- Escalate overdue cases to a coordinator.
- Escalate again to an oversight role if configured.

### Community micro-fix workflow

- Mark eligible ticket categories as community-resolvable.
- Create a micro-fix project with a budget cap, owner, target date, and evidence requirements.
- Record funding source.
- Support claim, approval, progress, submission, verification, and closure.
- Do not release funds automatically until verification rules are satisfied.

### Public status view

- Show anonymized issue type, approximate location, status, and date.
- Hide names, phone numbers, exact household locations, and sensitive details.
- Exclude sensitive categories from the public view or aggregate them.

### Reporting

The dashboard must calculate:

- Reports received.
- Unique tickets.
- Duplicate rate.
- Tickets by channel, zone, category, and responder.
- Median first-response time.
- Median closure time.
- SLA compliance.
- Reopened cases.
- Track A and Track B outcomes.
- Repeat reporting by opt-in or privacy-safe cohort measurement.
- Cost per report and cost per closed ticket when cost data is available.

## Non-functional requirements

- Mobile-first responsive interface.
- Clear error messages and low-bandwidth-friendly screens.
- Role-based permissions.
- Audit logging for sensitive actions.
- Encrypted transport and protected storage.
- Backups and recovery plan.
- Exportable data in CSV or JSON.
- Configurable zones, categories, SLAs, roles, and message templates.
- Accessibility suitable for users with low digital literacy.

## MVP acceptance criteria

The MVP is ready for a controlled pilot when a test user can submit a ticket, a coordinator can triage it, a responder can update it, a coordinator can verify closure, and the resident can receive the result. The full history must be visible to authorized staff, and private fields must not appear in public views.
