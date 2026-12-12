# Master project brief

## Project name

Closed-Loop Neighborhood Fix System

## One-sentence concept

A zero-app civic-response system that lets residents report local problems through WhatsApp, USSD/SMS, or trusted neighborhood stewards, then routes, tracks, escalates, and verifies each issue until closure.

## The problem

Residents can often report broken pipes, waste, blocked drains, streetlight failures, and facility problems. The failure happens after reporting: complaints are duplicated, sent to the wrong office, lost in email or paper processes, or left unresolved without feedback.

The product must solve the full loop:

```text
Report → classify → merge duplicates → assign owner → set deadline → act → verify → notify resident → analyze
```

## Target deployment

The initial model serves 100,000 residents divided into 20 zones of approximately 5,000 residents each. The first product release should support one pilot zone and be designed so additional zones can be added through configuration rather than a rewrite.

## Primary users

### Residents

People reporting local service problems. They may use smartphones, feature phones, mobile data, or no personal digital access.

### Neighborhood stewards

Trusted local representatives who submit reports for residents who need assistance. Examples include CHPS volunteers, market leaders, assembly aides, and community committee members.

### Responders

Municipal departments, utilities, waste operators, facility managers, and approved zone repair teams.

### Coordinators and administrators

People who classify, assign, escalate, verify, audit, and report on tickets.

### Oversight users

Municipal directors, regulators, funders, or community committees who need aggregate performance information without seeing unnecessary personal data.

## Initial issue categories

- Water leaks and broken pipes.
- Solid waste and overflowing collection points.
- Drainage and blocked culverts.
- Streetlight failures.
- Clinic, school, and public-facility maintenance.

The category list must be configurable.

## Product principles

1. No mandatory app download.
2. A report must create an actionable ticket.
3. Every ticket must have an owner and deadline.
4. Duplicate reports should increase confidence rather than create unnecessary work orders.
5. Residents should receive status information.
6. Small local issues should have a community resolution path.
7. Personal information should be private by default.
8. The system should work for a pilot before it is optimized for scale.
9. Use deterministic workflows before adding AI.
10. Use open or portable standards where practical.

## Resolution tracks

### Track A: institutional SLA loop

Large or specialized problems go to the responsible municipality, utility, or facility operator. The ticket has an SLA, status history, escalation rules, and closure evidence.

### Track B: community micro-fix loop

Small, localized problems can be claimed by an approved zone team. The team may use volunteer labor, a capped repair fund, donations, or a sponsor. Completion requires evidence and verification.

## Success definition for the first pilot

The pilot is successful when it demonstrates that:

- Residents can submit reports through at least two accessible channels.
- Reports are categorized and routed reliably.
- Duplicate reports are merged or attached as confirmations.
- Institutional and community responders can update cases.
- Overdue cases are visible to coordinators.
- A meaningful number of real problems are verified as fixed.
- Residents receive updates.
- The team can calculate cost per report and cost per closed ticket.
- The operating model can be explained to a municipality or competition judge.

## Out of scope for the first release

- A general-purpose AI chatbot.
- Automatic legal or political complaints processing.
- Payments to residents.
- Unverified public accusations against officials or providers.
- Fully automated issue classification without human override.
- Expansion to all 20 zones before the one-zone workflow is proven.

## Expected first deliverable from Claude

Claude should produce a build plan, confirm open decisions, propose a minimum viable architecture, define the first sprint, and identify the smallest working demo that can be tested with one pilot zone.
