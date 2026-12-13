# Business model and impact

How Nkabom Fix is paid for, who buys it, and what the pilot must measure to prove it is worth paying for.
Figures marked `[ ]` are blanks for the team to fill in from real quotes and the pilot. Do not present
them as facts until they are measured.

## 1. What we sell

> **Every complaint gets an owner, a deadline and proof it was fixed, and you can see it all on one screen.**

Nkabom Fix is a **service**, not just software: the system, plus coordination (a person who checks the queue
daily, chases late jobs and verifies fixes), plus reporting. It does **not** do repairs and does **not** take
money for public repairs.

## 2. Who pays for what

| Money | Who pays | Through Nkabom Fix? |
|---|---|---|
| Public repairs (Track A) | The responsible institution, from its own budget (water bills, assembly budget, waste contracts) | No. Nkabom Fix routes the job; the institution pays its own crew |
| Small community repairs (Track B) | A capped repair fund, donations or a sponsor; or volunteers | Recorded only. The system tracks the budget and releases it only after the fix is checked; the money moves outside the system |
| Running Nkabom Fix | Customers below (service fee), funders, sponsors | Yes: this is our income |

**We do not take a percentage of public repair money.** It would give us a reason to inflate jobs, make us
look like a contractor, and damage our position as a neutral referee. A flat service fee keeps incentives clean:
we are paid for making sure things get fixed, not for how much repairs cost.

**Private jobs ("Hire a fixer", pull request #7, not merged).** This would be a separate paid lane where
residents hire approved tradespeople for private work. A platform fee on *private* jobs is reasonable.
**Decision:** include it or not, and when. If included, keep it clearly separate so nobody feels they must
pay for a public problem to be fixed. Recommended: keep it off during the pilot.

## 3. Customers

In the order we expect to win them.

| # | Customer | Why they pay | How they pay |
|---|---|---|---|
| 1 | **Funders** (development agencies, NGOs, foundations, urban and water/sanitation programmes) | Evidence that infrastructure they fund is maintained and residents are served | Grant for the pilot, or paying for an assembly's first year |
| 2 | **"Small towns" with one owner**: gated estates, universities, hospital networks, market authorities, industrial parks, large landlords | Fewer complaints, proof of service, one decision-maker and their own budget | Monthly or yearly subscription per site |
| 3 | **Local government** (district, municipal and metropolitan assemblies) | Residents blame them for every drain and pile of waste. One place for complaints, proof of action, data for budgets | Yearly service fee per zone |
| 4 | **Utilities and service companies** (water, electricity for streetlights, waste operators) | Clean, located, de-duplicated complaints; evidence for regulators | Subscription for their service area |
| 5 | **Company sponsors** (telecoms, banks, mining firms) | Visible community investment | Sponsor a zone or the Track B repair fund |

Elected officials may want a constituency "fix it" service. Be careful: being seen as one party's tool would
cost trust with everyone else.

## 4. Pricing options

| Model | Unit | Fits | Price |
|---|---|---|---|
| Zone fee | Per zone of about 5,000 residents per year | Assemblies | `[ ]` |
| Site subscription | Per site per month | Estates, campuses, markets | `[ ]` |
| Set-up fee | One-off: zone boundary, categories, partner onboarding, training | Every new customer | `[ ]` |
| Coordination add-on | Our coordinator runs the queue, or theirs does | Customers without staff | `[ ]` |
| Sponsorship | Per zone, or a repair-fund contribution | Companies | `[ ]` |

Set prices **after** the pilot, from the measured cost per zone (section 5) plus a margin. The strongest
argument to a buyer is cost per verified fix compared with what they lose today.

## 5. Costs to run one zone

Fill in from real quotes; most are low at pilot scale.

| Cost | Notes | Per month |
|---|---|---|
| Coordinator | The largest cost. Part-time may be enough for one zone | `[ ]` |
| Steward support | Airtime, transport, small allowances | `[ ]` |
| Verifier | Site checks | `[ ]` |
| WhatsApp messages | Meta charges per conversation; updates outside the 24-hour window use paid templates | `[ ]` |
| Translation | Google charges per character; small for short messages | `[ ]` |
| Hosting (Vercel, Supabase) | Free or low tiers may cover a pilot; check limits | `[ ]` |
| Training and outreach | Posters, community meetings | `[ ]` |
| **Total per zone** | | `[ ]` |

Software is shared across zones, so cost per zone should fall as zones are added; coordination cost grows
with the number of reports.

## 6. What the pilot must prove (and the system already measures)

| Measure | Where it comes from |
|---|---|
| Reports received, by channel | Dashboard |
| Duplicate rate (many reports → one job) | Dashboard |
| Median time to first response and to fix | Dashboard |
| Deadline (SLA) compliance, by organisation | Dashboard |
| Verified fixes, and reopen rate | Dashboard |
| Resident satisfaction (1–5 rating) | Dashboard, weekly public summary |
| Track A vs Track B fixes | Dashboard |
| **Cost per report and cost per verified fix** | Pilot costs (section 5) ÷ dashboard counts |
| Before/after comparison | **To collect:** how long similar problems took before the pilot, from the partner's records or resident interviews |

**Targets for the pilot** (set with the partner before launch): `[ ]` reports, `[ ]` % verified fixed,
median `[ ]` days to fix, `[ ]` % satisfied.

## 7. Impact story (for partners, funders and judges)

- **Residents** report in under a minute, with no app, in their own language, and hear back.
- **Institutions** get clean jobs instead of scattered complaints, and evidence of performance.
- **Communities** fix small problems themselves with a transparent, checked budget.
- **Everyone** sees anonymised progress every week.

## 8. Risks

| Risk | Mitigation |
|---|---|
| Partners don't respond to jobs | Letter of intent; agreed deadlines; escalation to oversight; weekly partner meeting |
| Slow government procurement | Start with funder-paid pilots and private sites; convert to contracts after results |
| Leadership changes after elections | Agreements with the institution, not a person; politically neutral branding |
| Messaging costs grow with use | Encourage replies within 24 hours (free-form); summaries instead of many updates |
| Seen as a political tool | Neutral governance, public weekly summary, no named blame |
| Competitors or a free government app | Focus on what apps miss: coordination, verification, offline residents via stewards |

## 9. Next steps

1. Get real quotes for section 5 and fill in the blanks.
2. Agree pilot targets (section 6) with the institutional partner.
3. Approach one funder for the pilot and one private site as an early paying customer.
4. After 3 months of results, set prices and propose a yearly contract to the assembly.
