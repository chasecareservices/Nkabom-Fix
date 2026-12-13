# Deploying on Vercel + Supabase, with WhatsApp and Google Translate

This is the chosen pilot setup:

| Piece | Service | Notes |
|---|---|---|
| Website and API | **Vercel** | React build served as static files; FastAPI runs as one Python function at `/api/*` (`api/index.py`). |
| Database | **Supabase Postgres** | Connected through Supabase's connection pooler. |
| Photos and evidence | **Supabase Storage** | Private bucket. Files are only downloaded through the API, which checks the staff role first. |
| Resident messaging | **WhatsApp Cloud API** (Meta) | Webhook at `/api/channels/whatsapp/webhook`. |
| Languages | **Google Cloud Translation** + the website Translate menu | Staff work in English. Residents can write and read in their own language. |
| SLA reminders | Vercel Cron (daily) + GitHub Actions (hourly) | Both call `/api/cron/escalations` with `CRON_SECRET`. |

The Docker Compose setup in [DEPLOYMENT.md](DEPLOYMENT.md) still works if you ever move off Vercel.

> **Not yet tested against the live services.** Everything below was tested locally against PostgreSQL 16
> and against simulated Supabase Storage, WhatsApp and Google Translate APIs. These hosts are not
> reachable from the build environment. Do the first real run with test data, and follow the checklist
> at the end.
> Plan limits, prices and language lists change. Check them on each provider's site before you rely on them.

---

## 1. Supabase

1. Create a project. Pick the region nearest your pilot that Supabase offers, and save the database password somewhere safe.
2. **Storage → New bucket**, named `evidence`. Leave **Public bucket OFF**.
3. Click **Connect** at the top of the dashboard and copy two connection strings:
   - **Transaction pooler** (port **6543**). This becomes `DATABASE_URL` on Vercel.
   - **Session pooler** (port **5432**). Migrations and admin commands use this one, from GitHub Actions or your computer.

   Put your database password into both strings. Either `postgres://` or `postgresql://` works.
4. **Project Settings → API Keys**: copy a **secret** key (`sb_secret_…`) or the legacy `service_role` key.
   This key bypasses all access rules, so keep it only in Vercel's environment variables and never in the frontend.
5. Data API: Supabase normally publishes every table through its REST API. The app does not use that API:
   - The migrations turn on **row level security with no policies** on every table, so the public `anon` key can read nothing.
   - You can also turn the Data API off under **Project Settings → Data API**.

### Create the tables and the first admin

**Easiest: from GitHub, nothing to install.**
1. Repository **Settings → Secrets and variables → Actions → New repository secret**:
   - `MIGRATIONS_DATABASE_URL` = the **session** pooler URL (port 5432)
   - `ADMIN_PASSWORD` = the first admin's password (12+ characters)
2. **Actions → First-time setup (Supabase) → Run workflow**, type the admin's email and name, and run it.

It creates the tables, loads the starter configuration (no demo accounts) and creates the admin. Running it again is safe.

**Or from your computer:**

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

```bash
export DATABASE_URL='postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres'
export APP_ENV=production JWT_SECRET='<same as Vercel>' CONTACT_ENCRYPTION_KEY='<same as Vercel>'
alembic upgrade head
python -m app.seed --config-only
python -m app.create_admin --login admin@yourdomain --name "Pilot Admin"
```

Every new user's password must be at least 12 characters.

`--config-only` loads the starter organizations, categories and SLA policies. Next:
- Zones are Greater Accra, Rest of Ghana and Rest of Africa (set automatically). Reports from anywhere in Africa are accepted and go to the smallest zone that contains them. Adjust in **Settings → Zones** if needed.
- Add real staff in **Settings → Users**.

### Migrations after this

The workflow `.github/workflows/migrate.yml` runs `alembic upgrade head` whenever migrations change on `main`. You can also start it by hand from the **Actions** tab.

To set it up, add the repository secret **`MIGRATIONS_DATABASE_URL`** = the **session** pooler URL (port 5432).

Run the migration before (or right as) the new app version goes live. Migrations in this project only add things, so old code keeps working against a migrated database.

## 2. Vercel

1. **Add New → Project** and import this GitHub repository. Keep the root directory as the repository root; `vercel.json` configures the build.
2. **Settings → Environment Variables** (Production). Fill in the values below, then redeploy.

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `DATABASE_URL` | Supabase **transaction pooler** URL (port 6543) |
| `JWT_SECRET` | 48+ random characters: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `CONTACT_ENCRYPTION_KEY` | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. **Back it up: if you lose it, residents' contact details can't be read.** |
| `STORAGE_BACKEND` | `supabase` |
| `SUPABASE_URL` | `https://<ref>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | the secret key from step 1.4 |
| `SUPABASE_STORAGE_BUCKET` | `evidence` |
| `CRON_SECRET` | 32+ random characters. Vercel Cron sends it automatically. |
| `PUBLIC_URL` | your site URL; staff alerts link straight to the job |
| `CORS_ORIGINS` | your site URL, e.g. `https://nkabom-fix.vercel.app` (comma-separate several) |
| `PILOT_OPERATING_COST` | optional, for cost-per-closed-issue |
| WhatsApp and translation variables | see sections 3 and 4 |

Leave these unset:
- `AUTO_MIGRATE` and `RUN_BACKGROUND_JOBS`: they are off by default when Vercel runs the app.
- `SEED_DEMO_DATA`: it is refused in production.

The app refuses to start if a required setting is missing or unsafe. The function logs list every problem.

3. **Function region.** Under **Settings → Functions**, set the region to the one nearest your Supabase region, so each database query doesn't cross an ocean.
4. Check the deployment: `https://<your-app>/api/health` should return `{"status":"ok", ...}`. It also shows whether WhatsApp, translation and Supabase storage are switched on.

### SLA reminders and escalations

- `vercel.json` adds a Vercel Cron job that calls `/api/cron/escalations` daily at 07:00 UTC. The Hobby plan allows daily jobs only.
- For **hourly** checks, add the repository secrets **`APP_URL`** (your site URL) and **`CRON_SECRET`** (same value as on Vercel). `.github/workflows/sla-check.yml` then runs every hour. GitHub may delay scheduled runs by a few minutes.
- On Vercel Pro you can change the schedule in `vercel.json` to `"0 * * * *"` and skip the GitHub workflow.

### Serverless notes

- **Rate limiting.** The built-in per-IP limit on public endpoints only counts requests per function instance. On Vercel, also add a rate-limit rule in **Firewall** for `/api/reports` and `/api/public/*`.
- **Uploads** are limited to 4 MB on Vercel, because Vercel caps request bodies at about 4.5 MB. Phone photos are normally smaller. The limit is 5 MB elsewhere.
- **Cold starts.** The first request after a quiet period takes a second or two longer.

## 3. WhatsApp Cloud API

You need a Meta Business account, an app with the **WhatsApp** product, and a phone number registered to the WhatsApp Business Platform. Meta's test number is fine to start with.

1. **Access token.** In Business Settings, create a **System User** and give it the app with `whatsapp_business_messaging` (and `whatsapp_business_management`). Generate a token with no expiry. → `WHATSAPP_TOKEN`
2. **Phone number ID.** WhatsApp → API Setup → the number's *Phone number ID*, which is not the phone number itself. → `WHATSAPP_PHONE_NUMBER_ID`
3. **App secret.** App settings → Basic. → `WHATSAPP_APP_SECRET`. Every webhook call is checked against it, and unsigned or wrongly signed calls are refused.
4. **Verify token.** Any random string you choose. → `WHATSAPP_VERIFY_TOKEN`
5. **Privacy page.** Set `VITE_OPERATOR_NAME` (who runs the service) and `VITE_PRIVACY_CONTACT` (an email or phone number for privacy questions). The site then shows them at `https://<your-app>/privacy`. Put that URL in the Meta app under **App settings → Basic → Privacy policy URL**. Meta needs it before the app can be switched to **Live**, and only a Live app receives real customers' messages.
6. Redeploy, then go to WhatsApp → Configuration → Webhook:
   - Callback URL: `https://<your-app>/api/channels/whatsapp/webhook`
   - Verify token: same as above
   - Under webhook fields, subscribe to **messages**.
7. **Update template.** WhatsApp only delivers free-form messages within **24 hours** of the resident's last message. Later updates (for example "fixed and closed" days afterwards) must use an approved template:
   - Name: `ticket_update`. Category: **Utility**. Language: English.
   - Body with one variable: `Nkabom Fix update: {{1}}`
   - The app puts the whole update text into `{{1}}`.
   - If you use another name or language, set `WHATSAPP_TEMPLATE_NAME` and `WHATSAPP_TEMPLATE_LANGUAGE`.

   Until the template is approved, late updates show as **failed** in Messages, with Meta's error.
8. **Staff alert template.** Fixers, coordinators and oversight get job alerts on WhatsApp:
   - new job
   - reminder before the deadline
   - overdue
   - escalation to the coordinator, then to oversight

   Staff rarely message the number first, so these nearly always need a second approved template:
   - Name: `staff_alert`. Category: **Utility**. Language: English.
   - Body: `Nkabom Fix job alert: {{1}}`
   - Set `WHATSAPP_STAFF_TEMPLATE_NAME` if you use another name.

   Then in **Settings → Users**, fill in each person's **WhatsApp number for job alerts**. Staff who sign in with a phone number get alerts on that number automatically. Staff with no number only see alerts on the website (Messages page).

   Example alert: *New job NKF-ABCD2345: Water leak / broken pipe at Near the market. Due Thu 17 Dec 14:00 UTC. https://…/staff/tickets/12*
9. `DEFAULT_COUNTRY_CODE` (default `233`, Ghana) turns local numbers like `0244…` from the web form into WhatsApp format. That way, a resident who reports on the website and later messages on WhatsApp is recognised as the same person (for confirmations, RATE and REOPEN).

**What residents can do on WhatsApp**
- Say hi to get the category menu, then reply with a number. Share a **location pin** or type a landmark, describe the problem, and say yes or no to updates. They get a tracking ID.
- `STATUS <ID>` checks a report.
- `RATE <ID> 1-5` rates a closed report. `REOPEN <ID>` reopens it.
- `LANG ak` (or `ee`, `gaa`, `ha`, `dag`, `fr`, `en`) chooses the reply language.
- Send up to 3 **photos** with a report (a photo can be the first message; its caption can be the description).
- `STOP` deletes their number from their reports and ends updates.
- Voice notes and video get a polite "text, photos or location only" reply for now.

**What fixers can do on WhatsApp** (numbers set in Settings → Users): `JOBS`, `ACCEPT <ID>`,
`DECLINE <ID> <reason>`, `START <ID>`, `INFO <ID> <question>`, and a photo captioned `DONE <ID>` to finish a job.

Meta re-sends webhook calls it thinks failed. Each message ID is processed only once.

## 3a. SMS (SMS Gate) and email (SMTP)

Messages to phone numbers go by WhatsApp when it is set up. When WhatsApp is not set up, or a WhatsApp send fails, they go by **SMS** instead. Fixers who give an email address also get their approval and job messages by **email**.

**SMS Gate** uses an Android phone with a SIM card to send the texts (https://sms-gate.app):

1. Install **SMS Gateway for Android** on a phone with airtime or an SMS bundle. Keep it charged and online, and turn on **Start on boot**.
2. Turn on **Cloud server**. The app shows a **Username** and **Password**.
3. In Vercel → Settings → Environment Variables (Production), add:
   - `SMS_GATE_USERNAME`: the username
   - `SMS_GATE_PASSWORD`: the password
4. Redeploy. `/api/health` shows `"sms": true`.

Each text is sent from that phone's SIM, so the cost is your normal SMS rate. Never share the username or password in chats or screenshots. If they were shared, change the password in the app and update Vercel.

**Email over SMTP.** These are the same settings Nodemailer would use:

| Variable | Gmail example | Notes |
| --- | --- | --- |
| `SMTP_HOST` | `smtp.gmail.com` | Zoho: `smtp.zoho.com`. Brevo: `smtp-relay.brevo.com` |
| `SMTP_PORT` | `587` | 587 uses STARTTLS. 465 uses SSL |
| `SMTP_USERNAME` | your Gmail address | |
| `SMTP_PASSWORD` | a Gmail **App password** | Google Account → Security → 2-Step Verification → App passwords. Not your normal password |
| `SMTP_FROM` | `Nkabom Fix <you@gmail.com>` | Must be an address the account is allowed to send from |

Redeploy. `/api/health` shows `"email": true`.

Every message is listed in the outbox (Staff → **Messages**) with its channel and whether it was sent. A failed send keeps the reason, for example a wrong password, but never the password itself.

## 4. Google Translate

**Messages and reports (Cloud Translation API).**
1. In Google Cloud, create a project, enable **Cloud Translation API**, and attach billing.
2. **APIs & Services → Credentials → Create API key**. Restrict the key to the Cloud Translation API. → `GOOGLE_TRANSLATE_API_KEY`
3. What it does:
   - Detects the language of each WhatsApp description and website report and translates it to English.
   - Staff see the English text, with the resident's original underneath.
   - The resident's language is remembered. Their replies and status updates are translated into it.
   - Tracking IDs and the words RATE, REOPEN, STATUS, MENU and LANG are never translated, so residents can type them back.
4. If the key is missing or the API fails, everything carries on in English. A report or update is never blocked.
5. Check that Google supports each pilot language: Twi `ak`, Ewe `ee`, Ga `gaa`, Hausa `ha`, Dagbani `dag`. Read a few real translations with native speakers before launch, because quality varies by language.

**Website (Translate menu).**
- The top bar has a **Translate** link. Nothing is loaded from Google until a visitor clicks it.
- Google no longer offers this widget to new sites, although it still works today. If it stops working, visitors can use their browser's own Translate (in Chrome: right-click → Translate). The link then shows "Translate unavailable".

**Privacy.** Report descriptions and messages are sent to Google for translation. Contact details are not. Mention this in the resident privacy notice (doc 05).

## First real run checklist

- [ ] `/api/health` shows `whatsapp: true`, `translation: true`, `storage: "supabase"`
- [ ] Staff sign-in works; demo accounts do **not** exist
- [ ] Web report with a photo → the photo appears on the ticket and the `evidence` bucket stays private (its URL without the key returns an error)
- [ ] WhatsApp: hi → menu; full report with a location pin → tracking ID; `STATUS` works
- [ ] WhatsApp: send a photo first, then finish the report → the photo appears on the ticket
- [ ] A message in Twi → the ticket shows the English text plus the original; replies arrive in Twi
- [ ] Assign the ticket → the fixer's WhatsApp gets the `staff_alert` message with a working link
- [ ] From the fixer's phone: `ACCEPT <ID>`, `START <ID>`, then a photo captioned `DONE <ID>` → the job shows the photo and waits for verification
- [ ] From a number that is not staff, `ACCEPT <ID>` → the normal resident menu, and the job does not change
- [ ] Assign the ticket → the resident gets an update on WhatsApp (inside 24 h: plain text)
- [ ] After 24 h with no resident message, close the ticket → the update arrives through the template
- [ ] Messages page: no unexpected **failed** rows
- [ ] The Actions tab shows the hourly SLA check succeeding; an overdue test ticket escalates
- [ ] The migration workflow ran green against Supabase
