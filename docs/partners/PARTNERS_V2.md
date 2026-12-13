# Partners v2: how partner work is tracked

Partners v2 puts the partner operating policy into the system. A ticket now has one accountable owner at a time, separate clocks for each stage, a reason for every decline or hold, and a record of the routing rule that sent it.

## Onboarding a partner in the system

1. **Settings → Organizations → + Add.** A new partner starts **not ready**.
2. **Settings → Partner contacts.** Add the service owner, dispatch person, responder, escalation person and a backup. Each needs a phone number or an email. They do not need a Nkabom Fix account.
3. **Settings → Routing.** Add which categories the partner receives, in which areas, and for which kind of asset. Record the approval, for example "MOU signed 10 Jan 2027".
4. **Settings → Deadlines.** Set the accept, first-action and repair clocks you agreed with the partner.
5. **Send a test ticket.** On a ticket, choose the partner and tick "Send as a test ticket". Run it through accept, hold, done and verify. Test tickets are left out of the dashboard figures.
6. **Tick the readiness checklist** under Settings → Organizations → Edit. When every item is ticked, the partner is **ready** and can receive real tickets.

Partners that existed before Partners v2 start with every item ticked, so live work is not interrupted. Untick items for any partner that has not really been through onboarding.

## Stage clocks

Each clock starts when a ticket is assigned.

| Clock | Default | Met when | If missed |
|---|---|---|---|
| Accept or decline | 48 hours | The partner accepts or declines | The coordinator and the partner's escalation contact are alerted once |
| First action | Off | Work starts, or the ticket is put on hold with a reason | The coordinator and escalation contact are alerted once |
| Repair target | Per category (for example water leak 72 hours) | A verifier closes the ticket | Reminder 12 hours before. When overdue: coordinator and escalation contact. After the oversight delay: oversight and the partner's service owner |
| Next update (on hold) | 3 days, or the date the partner gives | The ticket moves off hold | The coordinator is asked to chase it |

Until a partner signs off on them, treat these as internal follow-up clocks. The resident's "assigned" message no longer promises a date. A coordinator can add `{due}` back in Settings → Messages.

## Reason codes

- **Decline** (sends the ticket back to the coordinator): wrong owner, not a service we provide, already reported, nothing to fix, need more details, other.
- **On hold:** waiting for details from the resident, need site access, contractor booked, waiting for materials, waiting for budget approval, another owner must act first, weather or safety, crew moved to an emergency, other.
- **Reject:** not actionable, duplicate, outside our area, private property, not a genuine report, other.

WhatsApp DECLINE replies are matched to "wrong owner" or "duplicate" from their words, or recorded as "other". INFO replies are recorded as "waiting for details from the resident".

## Routing directory

The most specific rule in force wins. A rule for one area beats an all-areas rule, a rule for one kind of asset beats an any-asset rule, and the newest rule wins a tie. On the ticket page, staff pick the kind of asset and the system suggests the organization. Choosing a different organization needs a note. Each ticket keeps a copy of the rule that applied when it was assigned, so later changes to the directory do not rewrite history.

## Partner reference

The coordinator or the assigned team can record the partner's own work-order number on the ticket. Staff can search tickets by it.

## Partner review (Dashboard)

For each partner, over the last 30 days, 90 days or 12 months:

- % accepted on time
- % with a first action on time
- % verified fixed
- % repaired by the target
- median and slowest-10% time to verified fix
- overdue now
- % reopened
- average rating
- decline and hold reasons

Rates appear only once a partner has at least 5 tickets in the period. Use the review for joint problem-solving, not as a league table.

## Emergencies

The report form now says that Nkabom Fix is not an emergency service, and tells people to call 112 in Ghana or their local emergency number. Confirm the emergency channel with each partner during onboarding.
