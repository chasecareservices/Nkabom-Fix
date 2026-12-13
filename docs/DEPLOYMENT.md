# Deploying the pilot

The pilot runs as four containers on one server: PostgreSQL, the API, the web front end, and
(optionally) Caddy for automatic HTTPS. Any host that runs Docker works: a small cloud VM
(2 vCPU, 2–4 GB RAM, 40 GB disk is plenty for one zone), a local data-centre server, or a managed
container platform.

## 1. Prepare the server

- Install Docker Engine with the Compose plugin.
- Point a domain name (for example `fix.example.org`) at the server's public IP.
- Open ports 80 and 443 to the internet. Keep the database port closed (the compose file does not publish it).

## 2. Configure

```bash
git clone <this repository> && cd Nkabom-Fix
cp .env.example .env
```

Fill in `.env`. Generate the secrets with the commands at the top of `.env.example`.

> **Keep a safe copy of `CONTACT_ENCRYPTION_KEY`** (for example in a password manager). Reporter phone
> numbers are encrypted with it. If it is lost, those contacts cannot be recovered, even from backups.

## 3. Start

```bash
docker compose --profile https up -d --build
```

The API applies database migrations on start. With `APP_ENV=production` it refuses to start if
secrets are missing or weak, if the database is not PostgreSQL, or if demo data is switched on.

Without a domain (internal testing only), leave out `--profile https` and use `http://<server>:8080`.

## 4. First-time setup

```bash
docker compose exec backend python -m app.create_admin --login you@example.org --name "Your Name"
docker compose exec backend python -m app.seed --config-only     # optional starter configuration
```

Then sign in and, under **Settings**:

1. Zones are Greater Accra, Rest of Ghana and Rest of Africa (set automatically by the database updates). A report goes to the smallest zone that contains it. Split them under Settings → Zones if needed.
2. Set the real organizations, categories and SLA hours agreed with partners.
3. Mark sensitive categories (hidden from the public page).
4. Create accounts for the coordinator, verifier, stewards and responders.
5. Adjust the message wording, if needed.

## 5. Backups

```bash
scripts/backup.sh                         # database + uploaded files into ./backups
```

Schedule it daily with cron (the script header has the line), and copy `backups/` off the server.
To restore (replaces all current data):

```bash
scripts/restore.sh backups/db-<stamp>.dump backups/uploads-<stamp>.tar.gz
```

Test a restore before the pilot starts, and again once a month, on a separate machine.

## 6. Updates

```bash
git pull
docker compose --profile https up -d --build     # migrations run automatically
```

Take a backup first.

## Operating notes

- The API runs as a single process on purpose: the SLA escalation job and the public rate limiter
  live in memory. That is enough for one or a few zones. Moving to several API processes needs a
  shared scheduler and rate-limit store first.
- Uploaded photos and evidence are kept in the `uploads` Docker volume. Move them to private object
  storage before scaling out.
- The staff map loads street tiles from `tile.openstreetmap.org` in the user's browser. That's fine for a pilot
  (attribution is shown); for heavier use, switch to a commercial or self-hosted tile provider.
- Logs: `docker compose logs -f backend`.
- Messaging (WhatsApp/SMS) still uses the mock provider: messages appear under **Messages** in the staff
  console but are not sent. Connecting a real provider is a separate step.

## Checked so far

Tested in a sandbox with these exact files, using Docker Compose in production mode:
- migrations applied on start; first admin created; starter configuration loaded; demo accounts refused
- a full ticket lifecycle through the web container (report → assign → resolve with evidence → verify)
- a backup, a simulated data loss, a restore, and the ticket and its evidence back intact
- security headers served; unsafe production settings refused at start

Not tested yet: the `https` profile with a real domain (needs a public server).
