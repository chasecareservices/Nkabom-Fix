# 08 — HCI review: applying IT-421 principles to Nkabom Fix

This review checks the site against the IT-421 Human-Computer Interaction course (weeks 1–8):

- human limits (week 1)
- Norman, Shneiderman and Nielsen (week 2)
- user-centred design (week 3)
- prototyping and usability evaluation (weeks 4–5)
- accessibility, WCAG 2.2 AA (week 6)
- designing for Ghana: mobile, low bandwidth, local languages (week 7)

**Result:** an automated WCAG 2.2 AA scan (axe-core, phone-sized screen) found problems on 11 of 15 pages before this review and none after. Each fix below names the principle, the evidence and a severity rating (0–4, week 2). A scan finds only part of the problems: the usability test plan at the end is the next step, and it needs real residents, fixers and staff.

## How the review was done

| Check (week 6, "quick checks anyone can do") | Tool | Pages |
| --- | --- | --- |
| Automated WCAG 2.2 A/AA scan | axe-core in Chromium, Pixel 5 size | 9 public, 6 staff |
| Touch target size | Script measuring every link, button and field | same 15 |
| Reflow (zoom) | 320 px wide screen, equal to 400% zoom on a laptop | 8 public |
| Keyboard only | Tab through the report form, check the focus ring | Report a problem |
| Error messages | Forced a server error, no connection and a rate limit | Report a problem |
| Low bandwidth | Size of the code a resident downloads | whole site |

## Fixes made

| # | Problem found | Principle broken | Severity | Fix |
| --- | --- | --- | --- | --- |
| 1 | A failed request showed "Request failed (500)". Residents could not tell whether their report was saved or what to do. | Nielsen 9 (help users recover from errors); WCAG 3.3.1/3.3.3 | 4 | Plain messages that say what happened and what to do, e.g. "Our server had a problem, so nothing was saved. Please try again in a few minutes." Separate messages for no connection, a slow network (45 s timeout), too many tries, a file that is too large and an expired sign-in. |
| 2 | When a staff sign-in expired, the page failed with no explanation. | Nielsen 1 (visibility of system status); WCAG 2.2.1 (enough time) | 3 | "Your sign-in has expired. Please sign in again." |
| 3 | Every page had the same browser-tab title. Screen reader users and people with several tabs could not tell pages apart. | WCAG 2.4.2 (page titled); Nielsen 1 | 3 | Each page has its own title, e.g. "Report a problem · Nkabom Fix". |
| 4 | Several error boxes, and success messages such as "Rating sent", were not announced by screen readers. | WCAG 4.1.3 (status messages); Norman (feedback) | 3 | Errors use `role="alert"`, success messages use `role="status"`. |
| 5 | Small headings (green on cream, 4.48:1) and the home page step numbers (gold on white, 3.62:1) were below the 4.5:1 minimum. They are hard to read outdoors in sunlight. | WCAG 1.4.3 (contrast); week 1 (perception: glare, older eyes) | 2 | Headings use the darker green (5.9:1). A new text gold is used for numbers, "due soon" labels and star ratings (5.7:1). |
| 6 | Header, footer and staff menu links were 22–40 px tall, as were the filter chips, the List/Map switch and the table "Edit" links. | Week 7 (44 pt / 48 dp targets); WCAG 2.5.8 (24 px minimum) | 2 | All of these are now at least 44 px tall. Small buttons are 40 px. |
| 7 | The Track page needed sideways scrolling on a 320 px screen (small phones, or 400% zoom). | WCAG 1.4.10 (reflow) | 2 | The tracking-number field now shrinks to fit. |
| 8 | The Translate button had no visible focus ring for keyboard users. | WCAG 2.4.7 (focus visible) | 2 | It shows the same focus ring as every other control. |
| 9 | The Users form said "min. 8 characters", while fixer and admin accounts and the setup guide said 12. | Shneiderman 1 (consistency); Nielsen 4 | 2 | Every account now needs 12 characters, and the form says so. |
| 10 | Residents downloaded every staff screen (queue, dashboard, settings) with the public site. | Week 7 (low bandwidth: lightweight pages) | 2 | Staff and fixer screens load only when opened. The code a resident downloads went from 128 KB to 112 KB (gzipped). |
| 11 | The Settings table had an empty column header. | WCAG 1.3.1 (info and relationships) | 1 | The header is named "Actions" for screen readers. |

## Already in place before this review

These meet the course principles and were left as they are.

| Principle | Where the site meets it |
| --- | --- |
| Recognition, not recall (Nielsen 6; week 1 memory) | Problem types are picture cards, not a typed list. WhatsApp offers numbered menus. Tracking IDs are short and in groups (NKF-XXXXXXXX). |
| Dialogs with closure (Shneiderman 4) | The report form has four numbered steps and ends with the tracking ID. The Track page shows a progress line from "Received" to "Verified". |
| Error prevention (Nielsen 5; Norman constraints) | Phone fields open the number keypad. Choosing a fixer and cancelling a paid job ask for confirmation. Photos are checked before anything is saved. A job cannot be closed without a photo, and someone other than the fixer must confirm it. |
| Visibility of system status (Nielsen 1) | Buttons show "Sending…" while busy. Loading states are announced. Every report has a public status page. |
| Match with the real world (Nielsen 2) | Plain words ("Where is it?", "Describe it"), landmarks as well as map pins, cedis for prices. |
| Universal usability (Shneiderman 2; week 7 Ghana) | Report on the website, on WhatsApp, or through a steward for people without smartphones. Write in any language: it is translated for staff and replies are translated back. A Translate menu covers Twi, Ewe, Ga, Hausa, Dagbani and French. |
| User control (Nielsen 3) | Residents can stay anonymous, reopen a report, rate the fix and reply STOP to updates. |
| Accessibility basics (week 6) | A "Skip to content" link, labelled fields, visible focus rings, reduced motion for people who turn animations off, and `lang="en"`. |
| Privacy and ethics (weeks 3 and 7) | Phone numbers are encrypted and never public. Public map locations are rounded to about 110 m. Data collection is minimal, with a privacy page under Ghana's Data Protection Act, 2012 (Act 843). |

## Still to do: needs real users

Weeks 3–5 say heuristics support but do not replace testing with people. These cannot be done from code.

### Personas to check in the pilot

These are starting guesses to confirm or correct in interviews, not research findings.

| Persona | Device and context | Main goal | Likely pain point |
| --- | --- | --- | --- |
| Resident on a basic phone | Feature phone, prepaid credit, may read Twi better than English | Report a broken pipe without travelling | Long WhatsApp menus; no smartphone for the website |
| Resident on a smartphone | Mid-range Android, buys data weekly | Report quickly with a photo and see progress | Data cost; not knowing whether anyone acted |
| Utility technician (fixer) | Smartphone, outdoors, gloves, bright sun | See the job and close it with a photo | Typing on site; glare; weak signal |
| Coordinator | Laptop at the assembly office | Sort reports, assign them and chase overdue jobs | Too many reports at once; duplicates |

### Usability test plan (week 5)

- **Who:** at least 5 residents (including 2 who prefer Twi and 1 aged 60 or over), 3 fixers and 1–2 coordinators.
- **Where:** the pilot neighbourhood, on the person's own phone and mobile data.
- **How:** think-aloud. Record success, time and errors. Rate each problem 0–4. Ask for consent first and record no names.

| Task | Who | Counts as success |
| --- | --- | --- |
| Report a leaking pipe near a landmark, with a photo | Resident | Gets a tracking ID within 3 minutes, without help |
| Check the report's progress the next day | Resident | Finds the status using only the tracking ID |
| Report the same problem on WhatsApp | Resident | Completes it from "hi" without help |
| Accept a job, then close it with a photo on WhatsApp | Fixer | The job shows "waiting for verification" |
| Assign three new reports and find one overdue job | Coordinator | Done within 5 minutes |

After the sessions, fix every severity 3–4 problem, then test again with 3 new people.

### Other checks to run by hand

- Screen readers: TalkBack (Android) and NVDA (Windows) on the report form and Track page.
- A slow connection and a low-cost phone: Chrome DevTools "Slow 4G", or a real entry-level Android.
- 200% text size in the phone's own settings.
- WhatsApp menus read aloud to someone with low literacy. Is the number of steps acceptable?
