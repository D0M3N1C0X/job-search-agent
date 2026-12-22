# The hosted beta: how to switch it on

**Switched off.** Since December 2026 the public app runs entirely in the
browser (`docs/app/`): no server receives a CV and nobody needs an account.
This hosted version, with sign-in and a server that reads CVs, is kept because
its code still runs and is tested, should a feature ever need a server. Nothing
below is live.

All the code is ready; what it needs is accounts, which the person running it
creates. No secret key goes into the repository.

| Piece | Where | Rough cost |
|---|---|---|
| Database, sign-in, CV storage | Supabase, region **Frankfurt (eu-central-1)** | free for a beta |
| Worker (reads CVs, scores) | An Ubuntu 24.04 VM in the EU (e.g. Hetzner CX22) | about €4–5 a month |
| Web app | GitHub Pages, `cloud/web/` (off: the site now publishes the in-browser app, `docs/app/`) | free |
| Sign in with Apple | Apple Developer Program | $99 a year |
| Sign-in link emails | Your own SMTP (e.g. Brevo, EU) | free under its limits |

## 1. Supabase
1. Create the project in the **Frankfurt** region.
2. Open the SQL Editor and run `cloud/supabase/migrations/0001_init.sql`.
3. Go to Authentication → Hooks → **Before User Created** → Postgres → `public.hook_before_user_created`.
   If your plan does not have this hook, there is a plan B: turn off "Allow new users to sign up" and invite people from Authentication → Users → Invite.
4. Go to Authentication → URL Configuration and set:
   - Site URL and Redirect URL: `https://d0m3n1c0x.github.io/job-search-agent/app/`
5. Go to Authentication → SMTP and set your own SMTP.
   Supabase's default SMTP only writes to the project's members, so invited people would never get the link.
6. Copy the project URL and the **anon/publishable** key into `cloud/web/config.js`. That key is public by design.

## 2. Google
1. In Google Cloud, open Credentials and create an OAuth client of type **Web application**.
2. Set the redirect URI to `https://<project>.supabase.co/auth/v1/callback`.
3. In Supabase, go to Authentication → Providers → Google and enter the Client ID and Client secret.

## 3. Apple
1. Join the Apple Developer Program.
2. Create a **Services ID** with Sign in with Apple enabled.
   - Domain: `<project>.supabase.co`
   - Return URL: `https://<project>.supabase.co/auth/v1/callback`
3. Create a `.p8` key for Sign in with Apple.
4. In Supabase, go to Providers → Apple and enter the Services ID and the client secret generated from the key.
   **The secret expires after six months at most**: set a reminder to generate a new one.
5. Anyone using "Hide My Email" gets an address made up by Apple, which is not on the invitation list. The app explains this on its sign-in page.

## 4. The worker
On the server, as root:
```bash
curl -fsSLO https://raw.githubusercontent.com/D0M3N1C0X/job-search-agent/main/cloud/deploy/setup.sh
bash setup.sh
nano /etc/jsa-worker.env
systemctl restart jsa-worker
journalctl -u jsa-worker -f
```
`/etc/jsa-worker.env` holds `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`. The file is mode 600 and the key never leaves the server.

To update the worker: `git -C /opt/job-search-agent pull && systemctl restart jsa-worker`.
For a manual run: `sudo -u jsa env $(cat /etc/jsa-worker.env) python3 -m jsa.cloud.worker --once`.

## 5. Inviting someone
```sql
insert into public.beta_allowlist (email, note) values ('name@example.com', 'a friend from Kraków');
```

## Before opening it
- Have `cloud/web/privacy.html` reviewed (it is a draft) and fill in the fields in square brackets.
- Do a full run with your own email: sign-in, CV, countries, areas, feed, "Download my data", "Delete my account".
