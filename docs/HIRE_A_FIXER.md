# Hire a fixer (paid private jobs)

Residents can hire approved local tradespeople for jobs at their own home, shop or compound and pay them directly.
**Public problems stay free.** A burst public pipe, a dark streetlight or a blocked public drain is still reported at
`/report` and handled by the Assembly or the utility through tickets.

## How it works

| Step | Who | Where |
|---|---|---|
| 1. Sign up with skills, work area, ID type and last 4 characters, and a mobile money number | Fixer | `/fixers/join` |
| 2. Approve, pause or reject. **Fixers can't sign in or see jobs until approved.** | Coordinator | Staff → **Fixers & paid jobs** |
| 3. Post a job: type of work, details, area, optional photo and exact location, name and phone | Resident | `/hire` |
| 4. Matching fixers get a WhatsApp alert and send a price and time | Fixer | `/fixer/jobs` |
| 5. Compare prices, ratings and jobs done, then choose one | Resident | private job link |
| 6. Start → before photo → after photo → **Mark as done** (an after photo is required) | Fixer | job page |
| 7. Confirm, rate 1–5 and tick "I have paid". Or **Report a problem**, which a coordinator settles. | Resident | private job link |
| 8. Rate the customer | Fixer | job page |

If the customer neither confirms nor reports a problem, the job is completed automatically
`HIRE_AUTO_CONFIRM_HOURS` (default 48) after the fixer marks it done. This runs with the scheduled SLA check.

## Trust features (December 2026)

| Feature | What it does | Where |
|---|---|---|
| More trades | Septic tanks and soakaways, boreholes and water tanks, solar/inverters/generators, AC and fridges, gates/locks/CCTV, fumigation, plus the original nine | `/hire` |
| Quick checks | Each trade asks 1–3 yes/no questions before posting (e.g. "Have you checked the pump's switch and fuse?") and gives a tip, so the fixer knows what is ruled out | `/hire`, step 1 |
| Check first | For hidden faults (roofs, septic, boreholes, solar) the customer can ask for a paid inspection first; fixers then send an inspection fee only, and the customer posts the repair afterwards | `/hire`, step 1 |
| GhanaPost GPS | Optional digital address. Like the exact map location, it is shown only to the chosen fixer while the job is under way | `/hire`, step 3 |
| Itemised prices | Fixers send labour, materials estimate, guarantee on the work and time needed; the customer sees the breakdown | fixer job page |
| Extra-cost approval | Extra work found on site is asked for in the app. Nothing is added to the price until the customer approves, and the fixer cannot mark the job done while a request is waiting | both job pages |
| Trust badges | A coordinator ticks "Ghana Card seen in person" and "References checked" for approved fixers; customers see the badges next to prices. The ID number itself is never stored | Staff → Hire a fixer |
| Private property referral | A coordinator can close a public report that is inside a home or compound; the resident is sent a Hire a fixer link with the trade already chosen | Staff report page |

| Find a fixer | Public directory at `/fixers` and profiles at `/fixers/<id>`: first name and last initial, area, trades, badges, ratings and written reviews. Only approved fixers who opted in (sign-up checkbox, or My profile) are listed; never phone numbers. "Get prices" opens a job post for that trade | `/fixers` |
| Fixer photos | Fixers add a profile picture and up to 8 captioned pictures of past work, plus years of experience and languages (My profile). Customers see them under each price ("See …'s work and profile"), in the directory and on the public profile. Every photo is re-encoded on the server (WebP, shrunk), which drops EXIF data such as the GPS position. Photos are served by an unguessable link, never for a rejected or switched-off fixer; coordinators can take a photo down in Hire admin | `/fixer/profile`, `/hire/admin` |

Not built yet, on purpose: in-app mobile money. That needs a registered business, a Paystack or Hubtel
account and Data Protection Commission registration first.

## Privacy and safety

- **Residents don't need an account.** Posting a job returns a secret key in the link (`/hire/job/HF-XXXXXX#k=…`).
  - The key sits after `#`, so browsers never send it to the server or write it to logs.
  - Only a hash of the key is stored.
  - The link is sent to the resident's phone and remembered on the device they posted from.
- **Fixers who haven't been chosen** see the job's area, description and problem photos. They never see the customer's name, phone or exact location.
- **Phone numbers and exact location** are shared both ways only once the customer accepts a price, and only while the job is under way.
- **Coordinators** see customer phone numbers masked.
- **Fixer accounts** are a separate role (`fixer`). They can't open tickets, resident reports or any staff page.
- **Personal data:**
  - Mobile money numbers and customer phones are encrypted, like resident contacts.
  - Only the last 4 characters of an ID are stored.
- **Audit log:** sign-ups, approvals, pauses and dispute settlements are recorded.

## Money

- **Stage 1 (built):** the customer pays the fixer in **cash**, and the app records it ("paid cash", or "cash unconfirmed"
  when the job was auto-confirmed or settled).
- **Platform fee:** `HIRE_PLATFORM_FEE_PERCENT` (default `0`) is calculated on the agreed price and shown to the fixer.
  In Stage 1 it's a record only, because cash goes straight to the fixer.
- **Stage 2 (to do):** mobile money held until the customer confirms, then paid out to the fixer's wallet minus the
  fee, through a licensed payment company such as Paystack or Hubtel.
  - The job already has `payment_method`, `payment_status` (`held`, `released`, `refunded`) and `payment_reference`
    fields, and fixers already give a MoMo number and network.
  - Before going live you need a registered business and a merchant account. Check with the payment company whether
    holding funds this way needs any Bank of Ghana approval.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `HIRE_PLATFORM_FEE_PERCENT` | `0` | Percentage of each agreed price kept by the platform |
| `HIRE_AUTO_CONFIRM_HOURS` | `48` | Hours after "done" before a silent customer's job is completed |

Messages to residents and fixers go through the same outbox as ticket updates (Staff → Messages). They use WhatsApp
when it is configured, with the approved `ticket_update` and `staff_alert` templates outside the 24-hour window.
