# Local development and integration tests

A multi-organization project review application. React + TypeScript, FastAPI, PostgreSQL 17 and Alembic. See [Operations](operations.md) for billing and AWS configuration.

## Start in the prepared workspace

From the tenantforge folder in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m scripts.localpg
.\.venv\Scripts\python.exe -m app.run
```

Open http://127.0.0.1:8000. Select **Get started** to register with a password of at least 12 characters. Open the latest matching text file in .local/dev/mail and paste the last line into the security code field. Existing password accounts also verify on next sign-in. Create an organization, then select Team to issue a code for a second email. Share it privately. Use a separate browser profile to register the invited address and verify their email, then enter the invitation code under Join your team. Existing users select Create or join workspace from the workspace menu. Submit a request, refresh as the owner and approve it.

Press Ctrl+C to stop the API. Run **.venv/Scripts/python.exe -m scripts.localpg stop** to stop the database. The private cluster and passwords persist under .local. Keep this directory private and out of source control. SQLite demo rows are not imported.

## Fresh Windows x64 checkout

Use Node 24, Python 3.12 and uv. For the PostgreSQL step, supply PG_BIN pointing to a PostgreSQL 17 bin directory or install the portable binaries below. This wrapper package has a prerelease suffix. The tested server reports PostgreSQL 17.12.

```powershell
uv venv --python 3.12
uv pip install -r requirements.txt
npm.cmd ci
npm.cmd install --no-save --ignore-scripts --package-lock=false @embedded-postgres/windows-x64@17.12.0-beta.19
$py = ".venv/Scripts/python.exe"
& $py -m scripts.localpg
& $py -m alembic upgrade head
npm.cmd run build
& $py -m app.run
```

Local PostgreSQL listens on 127.0.0.1 port 55437. For external PostgreSQL, skip the local database helper, provision a dedicated database and a separate login tf_app without ownership, superuser or BYPASSRLS. Set DATABASE_URL to the tf_app SQLAlchemy postgresql+psycopg URL and MIGRATION_URL to the schema owner URL for Alembic only. Keep migration credentials away from deployed API processes. Run migrations before serving. For development, start uvicorn app.main:app on port 8000 and npm run dev separately.

## Tests

Use the local cluster with DATABASE_URL and MIGRATION_URL unset. Browser automation requires installed Google Chrome. Test records persist in tenantforge_test.

```powershell
$py = ".venv/Scripts/python.exe"
$env:TF_TEST = "1"
& $py -m alembic upgrade head
& $py -m pytest tests -q
& $py -m scripts.restore_drill
& $py -m tests.check_browser
Remove-Item Env:TF_TEST
```


The 17 tests cover previous tenant boundaries, roles, concurrent decisions, stored password hashes, expiry, verification, recovery, rate limiting, policy snapshots, sequential review, decline, preferences, personal notifications, retry scheduling, stale reminders, signed OpenID Connect tokens, callback replay and simulated SMTP. Two dependency warnings concern the future transition from httpx to httpx2.

The browser suite drives three separate Chrome profiles through local mailbox verification, workspace creation, emailed invitations, policy publication, two review stages, preferences, password reset and sign-in. It also exercises the public demo, a decline, prior reviewer attribution and dark theme persistence. It checks horizontal overflow and runs axe-core at widths from 320 to 1440 pixels across the landing page, sign-in, queue, drawer, notifications, billing and operations. A clean automated scan does not establish full WCAG compliance. Chrome is the tested browser.

## Review rules

To try a full workflow, invite an admin and a member with distinct email addresses. As owner, open Workflows and publish a threshold of 500 USD. As member submit a request for 500 or more. The admin must approve first, then the owner. Use Refresh to pull changes between sessions. A decline at either stage ends the review. Any smaller request needs one independent admin or owner. Use zero to return to single review. The project stores the policy version and step count. New rules apply only to future submissions.

The author cannot decide. Two-stage submissions require a separate active admin and owner. If an admin is removed mid-review, assign an eligible replacement and refresh the review queue. A single-review submission without a second reviewer will wait until one joins. Workflow customization currently consists of an integer USD threshold and fixed roles.

## Notifications

The API writes in-app notices and encrypted email jobs alongside changes in one transaction. A worker runs during API uptime. New review assignments, advances and final outcomes create notifications. Pending reviews have one 24-hour reminder. The worker rechecks the stage, membership, preferences and role for reminders. Select Notifications to mark items read and opt out of project email. Security and invitation messages remain enabled. The inbox shows the latest 50 notices. Activity shows 15 events.

Delivery uses PostgreSQL row locking, six attempts with exponential backoff and stable Message-ID values. Operators should inspect jobs at attempts=6. Delivery is at least once. A crash between sending and committing can duplicate a message. Email already delivered to the local development folder is plaintext. Never expose .local or share it.

## Authentication and configuration

Register or sign in at /api/auth/register or /api/auth/login. If the response contains verify=true, POST the token to /api/auth/verify. Verification and recovery codes are single-use, valid for 30 minutes. POST /api/auth/forgot with email and /api/auth/reset with token and password. Reset revokes all sessions. POST /api/auth/logout or /api/auth/logout-all to sign out. The APIs require X-TenantForge set to 1 for mutations. View schemas at /docs.

Passwords use Argon2id. Sessions are opaque, digest-backed, HttpOnly and SameSite Strict with a 12-hour lifetime. Auth limits use PostgreSQL counters for account or code and IP per route, with 8 and 100 attempts respectively per 10 minutes. Only trust forwarding headers from controlled proxies.

Under /api/organizations/{org}, GET /workspace includes policy, personal notices, membership and activity. Owners POST /workflows with threshold, issue /invitations and PATCH /members/{uid}. POST /api/invitations/accept accepts a matching 48-hour code. POST /projects and /projects/{pid}/decision to submit and decide. PATCH /preferences with email_enabled or POST /notifications/read to manage notifications.

### External integrations

Local mode is intended for loopback development. No external providers are required. Never run local mail mode on a public host.

- Configure SMTP_HOST, SMTP_PORT (implicit TLS, default 465), SMTP_USER, SMTP_PASSWORD and SMTP_FROM for delivery. Set TF_MAIL_KEY to a persisted Fernet key before queuing mail on a new deployment. Keep the same key across processes and restarts. Local mode generates a private key automatically.
- For HTTPS set TF_SECURE=1, configure SMTP and TF_MAIL_KEY, and terminate TLS at a trusted gateway. No public deployment or certificate is included.
- Optional SSO uses OIDC_ISSUER, OIDC_CLIENT_ID, OIDC_CLIENT_SECRET, OIDC_CALLBACK (absolute HTTPS URL ending /api/auth/callback), and TF_STATE_SECRET (at least 32 random characters). Register the callback with your provider. Authorization code flow uses S256 PKCE, signed state session and nonce. Identities are keyed by issuer and subject. Verified email is required. Matching password accounts are never automatically linked.
- Test integrations used a local signed provider fixture and mocked SMTP transport. Validate real credentials and delivery in staging. Production still needs operational monitoring, key management, backup and security review.

Database row policies use transaction-local tenant and actor IDs. Notifications are scoped to the recipient. The API enforces roles. The runtime database credentials and worker are trusted infrastructure.
