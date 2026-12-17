# TenantForge development roadmap

TenantForge helps teams decide who can approve project requests and keeps a record of each decision. The first release targets internal project intake. Use fictional organizations throughout development.

## 1. Core features and delivery sequence

| Milestone | Deliverable | Release check |
| --- | --- | --- |
| A · Local prototype | Seed two organizations, switch demo identities, submit projects with a rationale, review the queue, approve or decline and inspect history | A member can submit, a different authorized reviewer can decide once, another tenant cannot see the project |
| B · Private beta | OIDC login, organization creation, invitations, administrator and member management, project assignment, search and pagination | Revoking membership removes access immediately. Last owner cannot be removed |
| C · Workflows | Versioned approval rules by budget, sequential reviewers, reminders and email preferences | Existing requests keep their original rules. Retried notifications send once |
| D · Commercial release | Stripe test checkout, customer portal, seat limits, usage reporting, audit exports | Duplicate or out-of-order events cannot grant extra seats |
| E · Operations | SSO configuration, retention policies, monitoring, restore drills and accessible admin screens | Pass isolation, accessibility and recovery gates below |

## 2. Architecture

Start with a modular monolith. React and TypeScript call FastAPI under /api. Vite proxies during development. Use SQLAlchemy with SQLite for offline demos and PostgreSQL for shared environments. Keep synchronous decisions in one database transaction with their audit records. Use a conditional update on pending status to avoid competing decisions.

Beta request path: TLS gateway → FastAPI → verified session → membership lookup → tenant-scoped service → PostgreSQL. Derive user identity from the session. Treat workspace selection as untrusted. Require both membership and resource ownership by the selected tenant. Apply PostgreSQL row-level security with transaction-local tenant context, a non-owner runtime role and a separate migration role. Never run the demo identity selector on a shared server.

For asynchronous work, insert outbox rows in the same transaction. A dispatcher publishes IDs to Celery via Redis. Workers reload tenant context, deduplicate by event ID, retry with backoff and surface exhausted jobs. Key caches and rate limits by tenant and user. Record request ID, latency, error code and tenant ID without logging secrets or project content.

## 3. Relational schema

A uses integer keys, UTC timestamps and seeded users. Introduce Alembic before shared deployments. Use composite references for tenant-owned relationships.

| Table | Keys and fields |
| --- | --- |
| organizations | id PK, name unique |
| users | id PK, name. Add unique issuer and subject pair at B |
| memberships | PK (org_id, user_id), FKs to organizations and users, role member/admin. Add owner at B |
| projects | id PK, org_id, title, rationale, status pending/approved/declined, creator_id, created_at. Unique (org_id,id), composite creator FK to memberships |
| events | id PK, org_id, project_id, actor_id, action, created_at. Composite project and membership FKs. Application only appends. Restrict UPDATE and DELETE at database level for beta |
| invitations | id PK, org_id, email, role, token_hash unique, expires_at, accepted_at |
| workflow_versions / steps | version PK, org_id, policy JSON, steps keyed by version and position, reviewer role. Store version on project |
| outbox | event_id PK, org_id, kind, payload, attempts, available_at, delivered_at |
| subscriptions / usage | org_id PK, unique Stripe customer and subscription IDs, plan, status, period_end. Usage keyed by org, metric and period |
| webhook_receipts | provider_event_id PK, received_at, processed_at |

Index projects by (org_id,status,created_at) and events by (org_id,id). Soft-disable memberships so historical attribution survives. Add constraints for allowed roles and states. Archive projects instead of cascading history deletion.

## 4. HTTP contract

JSON under /api. Local prototype uses X-Demo-User and X-Org headers for scoped routes. Beta replaces the identity header with secure HTTP-only session cookies and CSRF protection. Return 403 for insufficient membership or role, 404 for inaccessible resources, 409 for stale decisions and 422 for invalid bodies.

| Stage | Method and route | Contract |
| --- | --- | --- |
| A | GET /health, GET /demo | Readiness and local identity choices |
| A | GET /workspace | Current organization's projects and recent audit events |
| A | POST /projects | title and rationale → 201 with ID |
| A | POST /projects/{id}/decision | status approved or declined → recorded status. Admin only, no self-review |
| B | GET /auth/login, GET /auth/callback, POST /auth/logout | OIDC authorization code with PKCE, state and nonce |
| B | GET /me, POST /organizations | Profile with memberships, create organization and owner atomically |
| B | POST /invitations, POST /invitations/{token}/accept | Admin issues expiring single-use invite, verified recipient accepts |
| B | GET /members, PATCH /members/{id} | List, change role or disable membership |
| B | GET /projects, GET /events | Filter by status or actor, cursor pagination |
| C | POST /workflows, GET /workflows, PATCH /preferences | Publish rules, inspect versions, configure email |
| D | POST /billing/checkout, POST /billing/portal, GET /usage | Owner billing actions and metered totals |
| D | POST /webhooks/stripe | Verify signature against raw bytes before storing receipt and scheduling reconciliation |

## 5. Frontend

Start with a responsive workspace, project intake form, status filters, review controls and audit timeline. Keep API transport separate. At B split into app shell, features/projects, features/members, features/audit and shared form controls. Add routes /o/:org/projects, /o/:org/projects/:id, /o/:org/members, /o/:org/activity and /o/:org/settings/billing. Scope query keys by identity and organization. Cancel obsolete requests on switch. Include loading, empty, validation and conflict states. Use keyboard-operable controls, visible focus and text status labels.

## 6. Testing gates

- A: pytest against disposable databases. Verify filtered reads and writes, forged organization, invalid input, member denial, self-review, repeated decisions and audit consistency. Type-check and build React. Smoke test the proxy.
- B: run migrations from empty and previous versions in PostgreSQL CI. Test RLS using the runtime role, concurrent decisions, revoked sessions and pooled connection reuse. Vitest and Testing Library cover forms and stale responses. Playwright runs submit → review → verify in separate contexts. Run axe and manual keyboard checks.
- C–D: simulate worker restarts, webhook replay, signature failures, timeouts and seat-limit races. Load test with synthetic tenants. Target p95 below 300 ms for list reads at 50 requests/s and report actual results.
- E: restore a backup into isolated staging and verify row counts and tenant boundaries before launch.

## 7. Deployment

Keep A loopback-only. At B build a non-root API container and static frontend in GitHub Actions. Run lint, tests, dependency checks and migration checks on pull requests. Publish tagged images to ECR. Deploy staging on ECS Fargate behind an ALB with private RDS PostgreSQL, Secrets Manager and CloudWatch. Serve static files via CloudFront and private S3 with /api routed to the ALB and caching disabled. Add ElastiCache and separate workers at C.

Require real auth and removal of demo endpoints before public access. Apply additive migrations once, deploy a canary, smoke-test two tenants, then promote. Roll back to the previous image on elevated errors. Defer destructive schema changes until old versions are retired. Enable point-in-time recovery, alert on failed decisions and queue age, and set budget alerts before provisioning.
