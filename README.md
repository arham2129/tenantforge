# TenantForge

[![Verify TenantForge](https://github.com/arham2129/tenantforge/actions/workflows/ci.yml/badge.svg)](https://github.com/arham2129/tenantforge/actions/workflows/ci.yml)

TenantForge helps teams approve project budgets across separate workspaces. Each request keeps the review rules that applied when it was submitted, so a policy change never moves the goalposts for an in-flight decision.

[Watch the 18-second dashboard walkthrough](docs/tour.mp4) · Captioned MP4 using project screenshots

![TenantForge railway poster for project approvals](docs/social-preview.jpg)

![Owner queue with a two-stage review and a completed request](docs/requests.png)

[Landing page](docs/landing.png) · [Review drawer](docs/detail.png) · [Dark theme](docs/dark.png) · [Mobile queue](docs/mobile.png)

## Try a review

After [local setup](#local-setup), open the home page and select **How it works** or scroll to **Choose a budget**. Compare a $2,400 request with a $12,400 request under the sample $5,000 threshold. Open **Platform migration** in the queue and approve or decline it as the owner. **Reset demo** restores the sample queue. This works without an account and writes no decisions to the database.

![Review drawer showing the prior decision and remaining approval](docs/detail.png)

### Run the full workflow with three accounts

1. Create a workspace and invite a member and an admin.
2. As owner, set the two-step threshold to $500 under **Workflows**.
3. As member, submit a $1,800 proposal. The admin reviews it first. The owner makes the final decision.
4. Check the member’s notifications, then download the audit CSV from **Operations**.

Use separate browser profiles for each account. The local mail worker writes invitation and verification codes to `.local/dev/mail`. Use **Refresh** to see changes from another session.

## Engineering decisions

| Problem | Implementation |
| --- | --- |
| One account belongs to multiple organizations | FastAPI checks current membership. PostgreSQL enforces row policies using transaction-local workspace and actor IDs. |
| Two reviewers click at once | A row lock serializes decisions. Each transaction checks the stage and records its audit event before committing. |
| Mail delivery fails | An encrypted PostgreSQL outbox commits with the business action. Workers claim jobs with SKIP LOCKED and retry with backoff. |
| Stripe retries or reorders events | Signed test events trigger a current subscription lookup. Receipt IDs prevent replay, and failed processing rolls back the receipt. |
| The last seat has two claimants | Membership activation locks the organization’s billing row before counting active seats. |

**Stack** — React, TypeScript, Vite, FastAPI, SQLAlchemy, Alembic, PostgreSQL 17, Playwright, Docker and AWS CDK.

## Local setup

Use Python 3.12, Node 24 and PostgreSQL 17. [Windows setup and verification codes](docs/setup.md) include a portable database option.

On Linux or macOS, create a local database named `tenantforge` and a separate login `tf_app` without superuser or row-security bypass privileges. Set `MIGRATION_URL` for the database owner and `DATABASE_URL` for tf_app using the SQLAlchemy `postgresql+psycopg://` scheme.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m alembic upgrade head
npm ci
npm run build
python -m app.run
```

Open [TenantForge](http://127.0.0.1:8000) or the [API explorer](http://127.0.0.1:8000/docs). Local mode uses no external email or payment service.

## Repository layout

| Directory | Contents |
| --- | --- |
| [app/](app/) | FastAPI service, billing, reviews, mail worker and runtime entry points |
| [src/](src/) | React and TypeScript frontend |
| [tests/](tests/) | Integration tests, shared fixtures and browser checks |
| [scripts/](scripts/) | Local PostgreSQL setup and restore drill |
| [migrations/](migrations/) | Alembic revisions |
| [ops/](ops/) | AWS CDK infrastructure and deployment checks |

## Verification and deployment

The test suite covers authentication, cross-tenant access, concurrent approvals, seat limits, delivery failures and signed Stripe fixtures. The browser test drives three separate accounts and runs axe on desktop and mobile screens. The recovery drill restores a test snapshot into a disposable database and verifies isolation.

- [Setup, integration settings and tests](docs/setup.md)
- [Stripe test billing, AWS staging and rollback](docs/operations.md)
- [Development roadmap](docs/ROADMAP.md)
- [Design review](DESIGN.md) · [Billing screen](docs/billing.png) · [Mobile operations](docs/operations.png)

The AWS workflow requires manual dispatch and configured cloud resources. Stripe is restricted to test mode. This repository does not include credentials, database files or private mail.

## License

[MIT](LICENSE) © 2026 Irham Shafi.
