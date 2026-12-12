# Closed-Loop Neighborhood Fix System

## Claude project handoff pack

This folder contains the documents needed to plan and build the first version of the Closed-Loop Neighborhood Fix System.

## Recommended reading order

1. `01_MASTER_PROJECT_BRIEF.md` — the complete project context and goals.
2. `02_PRODUCT_REQUIREMENTS.md` — what the product must do.
3. `03_TECHNICAL_ARCHITECTURE.md` — recommended system design.
4. `04_PILOT_OPERATIONS_PLAN.md` — how the first neighborhood pilot will operate.
5. `05_DATA_PRIVACY_AND_SAFETY.md` — privacy, access, and safeguarding requirements.
6. `06_BUSINESS_MODEL_AND_IMPACT.md` — revenue model, metrics, and competition positioning.
7. `07_CLAUDE_KICKOFF_PROMPT.md` — ready-to-paste instructions for Claude.

## How to use this pack

Give Claude all files in this folder, then paste the kickoff prompt. Ask Claude to begin with a product and technical plan before writing production code.

Claude should treat the pricing, policy, and research figures in the original concept as planning assumptions until they are independently verified. It should not present unverified figures as confirmed facts.

## Suggested first milestone

Build a working pilot for one 5,000-resident zone with:

- WhatsApp or a mock messaging intake flow.
- A steward web form.
- Ticket creation and status tracking.
- Duplicate detection using location and category.
- Assignment to an institution or zone team.
- SLA countdown and overdue escalation.
- Resident confirmation messages.
- An administrator dashboard.
- A basic anonymized public status view.
