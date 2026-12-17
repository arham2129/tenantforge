# Operator guide

## Billing

Free workspaces allow three active members including the owner. Team allows 25. Override FREE_SEATS and TEAM_SEATS with positive integers. Team represents a flat recurring subscription. Monthly UTC request counts are informational. No per-request overages are charged. After a downgrade existing members retain access and additional activations stop until capacity is available.

Set STRIPE_SECRET_KEY to a test secret, STRIPE_PRICE_ID to a recurring test price, STRIPE_WEBHOOK_SECRET to the endpoint signing secret and APP_URL to the frontend origin. Configure the Stripe test customer portal. Send checkout.session.completed, customer.subscription.created, customer.subscription.updated, customer.subscription.deleted, invoice.paid and invoice.payment_failed to POST /api/webhooks/stripe. Use the unmodified request body. See [Stripe webhook handling](https://docs.stripe.com/webhooks) and [subscription filtering](https://docs.stripe.com/api/subscriptions/list).

Owners can start checkout, open the customer portal or synchronize the subscription manually. The redirect does not grant access. Entitlement requires a matching active subscription and a future period end. With no test configuration, the controls explain why checkout is unavailable. Before release, exercise a Stripe sandbox purchase, portal cancellation and renewal against the deployed endpoint.

## Workspace operations

Owners can export CSV audit history, inspect pending work and failed project deliveries, and select 30, 90 or 365 days of notice retention. The worker removes expired notices, sessions and authentication codes every five minutes. Audit records remain. Requiring SSO is only available to an owner already authenticated through the configured issuer. Verify every required reviewer has access before enforcement.

## AWS staging

The CDK stack uses a two-AZ VPC, private Fargate API and mail services, encrypted RDS PostgreSQL, Secrets Manager, a TLS application load balancer, CloudFront, private S3 and CloudWatch. The CDK bootstrap repository stores container images by content hash. A migration container takes a PostgreSQL advisory lock before each task starts. The runtime container receives only the restricted database password. PostgreSQL is the queue, so no Redis cluster is required.

1. Use a dedicated staging account. Bootstrap CDK in the target region. Prepare a public Route 53 zone where tf-origin is unused. Confirm charges for NAT, ALB, RDS, ECS and traffic before deploying. The account-wide $100 monthly budget sends an alert at 80% and does not cap spending.
2. Create a Secrets Manager JSON secret named tenantforge/config with SMTP_HOST, SMTP_USER, SMTP_FROM, SMTP_PASSWORD, TF_MAIL_KEY, STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET, STRIPE_PRICE_ID, OIDC_ISSUER, OIDC_CLIENT_ID, OIDC_CLIENT_SECRET and TF_STATE_SECRET. All keys must exist. Use empty strings for inactive optional Stripe and OIDC integrations. Use a persistent Fernet key for TF_MAIL_KEY. Configure SMTP over implicit TLS on port 465.
3. Create a staging GitHub environment with required reviewers. Restrict AWS OIDC trust to repo:arham2129/tenantforge:environment:staging and audience sts.amazonaws.com. Configure secrets AWS_ROLE_ARN and ORIGIN_KEY (at least 32 random alphanumeric characters), and variables AWS_REGION, ZONE_NAME, ZONE_ID and ALERT_EMAIL. Restrict access to generated CloudFormation templates because origin headers appear there.
4. Run **Release staging** on main. Tests run first. CDK publishes the image, deploys the services and updates UI assets. Confirm the SNS subscription. Register the CloudFront URL plus /api/auth/callback with the identity provider. Update the Stripe webhook endpoint. Replace any placeholder secrets and restart tasks after rotation.
5. Check /api/ready, review logs, create two test tenants, confirm access isolation, submit a request and verify mail delivery. Test billing before allowing external users. Staging uses a rolling update with one extra API task and ECS circuit-breaker rollback. It does not perform percentage-based traffic shifting.

## Incident response and restore

Inspect target 5xx, unhealthy hosts and QUEUE_ALARM in CloudWatch. Review SMTP credentials and the affected mail jobs before retrying. A failed ECS rollout rolls back to the previous healthy task set. For an application regression revert the release commit, rerun CI and deploy again. Avoid destructive schema rollback while running tasks depend on new columns.

RDS keeps seven days of automated backups. For a live drill restore to a new private instance at the selected time, disable delivery, check migration revision and table counts, then validate the tf_app role with two synthetic tenants before considering cutover. Reconcile any missing billing events and rotate credentials as needed. Never point a drill worker at production SMTP.

The local command `python -m scripts.restore_drill` uses only tenantforge_test on loopback. It copies eleven business tables in one consistent snapshot and restores them into a fresh database. Sessions, transient auth codes, queued mail and rate counters are intentionally omitted. It resets sequences, compares row counts, checks isolation and drops only the generated database. This drill does not certify AWS point-in-time recovery.
