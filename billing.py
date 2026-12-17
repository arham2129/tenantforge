import os, json, csv, io, time
import httpx, stripe
from fastapi import Request, Response, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool


def sql(db, statement, **params):
    return db.execute(text(statement), params)


def account(db, org, lock=False):
    return (
        sql(
            db,
            "select * from accounts where org_id=:o" + (" for update" if lock else ""),
            o=org,
        )
        .mappings()
        .one()
    )


def paid(a):
    return bool(a.paid and a.period_end and a.period_end > time.time())


def cap(a):
    return int(
        os.getenv("TEAM_SEATS", "25") if paid(a) else os.getenv("FREE_SEATS", "3")
    )


def seats(db, org):
    return sql(
        db, "select count(*) from memberships where org_id=:o and active", o=org
    ).scalar()


def reserve(db, org, uid):
    a = account(db, org, True)
    if not sql(
        db,
        "select active from memberships where org_id=:o and user_id=:u",
        o=org,
        u=uid,
    ).scalar() and seats(db, org) >= cap(a):
        raise HTTPException(
            409, "Seat limit reached. Ask the owner to free a seat or upgrade."
        )


def meter(db, org):
    sql(
        db,
        """insert into metering values(:o,date_trunc('month',now() at time zone 'UTC')::date,1)
 on conflict(org_id,period) do update set requests=metering.requests+1""",
        o=org,
    )


def configured():
    return bool(
        os.getenv("STRIPE_SECRET_KEY", "").startswith("sk_test_")
        and os.getenv("STRIPE_PRICE_ID")
        and os.getenv("STRIPE_WEBHOOK_SECRET")
        and os.getenv("APP_URL")
    )


def stripe_call(path, data, key=None, read=False):
    if not configured():
        raise HTTPException(503, "Stripe test billing is not configured.")
    headers = {"Authorization": "Bearer " + os.environ["STRIPE_SECRET_KEY"]}
    if key:
        headers["Idempotency-Key"] = key
    try:
        r = httpx.request(
            "GET" if read else "POST",
            "https://api.stripe.com/v1/" + path,
            headers=headers,
            timeout=8,
            **({"params": data} if read else {"data": data}),
        )
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Stripe is unavailable. Retry shortly.")


def sync(db, org, customer):
    data = stripe_call(
        "subscriptions",
        {
            "customer": customer,
            "status": "active",
            "price": os.environ["STRIPE_PRICE_ID"],
            "limit": 1,
        },
        read=True,
    )["data"]
    sub = data[0] if data else {}
    item = next(
        (
            i
            for i in sub.get("items", {}).get("data", [])
            if i["price"]["id"] == os.environ["STRIPE_PRICE_ID"]
        ),
        {},
    )
    end = item.get("current_period_end") or sub.get("current_period_end")
    active = bool(
        item
        and end
        and end > time.time()
        and sub.get("customer") == customer
        and sub.get("status") == "active"
    )
    sql(
        db,
        "update accounts set paid=:a,subscription=:s,period_end=:e where org_id=:o",
        a=active,
        s=sub.get("id") if active else None,
        e=end if active else None,
        o=org,
    )


def reconcile(engine, event):
    if event.get("livemode") is not False or event.get("type") not in (
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
        "checkout.session.completed",
        "invoice.paid",
        "invoice.payment_failed",
    ):
        return {"ignored": True}
    customer = event["data"]["object"].get("customer")
    if not customer:
        return {"ignored": True}
    with engine.begin() as db:
        sql(db, "select set_config('tf.customer',:c,true)", c=customer)
        org = sql(
            db, "select org_id from accounts where customer=:c", c=customer
        ).scalar()
        if not org:
            return {"ignored": True}
        sql(db, "select set_config('tf.org',:o,true)", o=str(org))
        account(db, org, True)
        if not sql(
            db,
            "insert into receipts(event_id) values(:i) on conflict do nothing",
            i=event["id"],
        ).rowcount:
            return {"duplicate": True}
        sync(db, org, customer)
    return {"ok": True}


class Policy(BaseModel):
    retention: Literal[30, 90, 365]
    sso: bool


def install(app, base, session, engine, audit, issuer):
    @app.get(base + "/usage")
    def usage(org: int, req: Request):
        with session(req, org, ["owner"]) as (db, u):
            a = account(db, org)
            counts = (
                sql(
                    db,
                    "select period,requests from metering where org_id=:o order by period desc limit 12",
                    o=org,
                )
                .mappings()
                .all()
            )
            return dict(
                plan="Team" if paid(a) else "Free",
                limit=cap(a),
                seats=seats(db, org),
                history=counts,
                configured=configured(),
                customer=bool(a.customer),
                period_end=a.period_end,
                retention=a.retention,
                sso=a.sso,
                issuer=issuer,
                can_enforce=bool(issuer and u.issuer == issuer),
                pending=sql(
                    db,
                    "select count(*) from projects where org_id=:o and status='pending'",
                    o=org,
                ).scalar(),
                failed=sql(
                    db,
                    "select count(*) from mail where org_id=:o and attempts>=6",
                    o=org,
                ).scalar(),
            )

    @app.post(base + "/billing/{action}")
    def billing(org: int, action: Literal["checkout", "portal", "sync"], req: Request):
        with session(req, org, ["owner"]) as (db, u):
            if not configured():
                raise HTTPException(503, "Configure Stripe test billing first.")
            a = account(db, org, True)
            home = os.environ["APP_URL"].rstrip("/") + "/?org=" + str(org)
            customer = a.customer
            if action == "checkout":
                if not customer:
                    customer = stripe_call(
                        "customers", {"metadata[workspace]": org}, f"tf-org-{org}"
                    )["id"]
                    sql(
                        db,
                        "update accounts set customer=:c where org_id=:o",
                        c=customer,
                        o=org,
                    )
                else:
                    sync(db, org, customer)
                    if paid(account(db, org)):
                        return {"url": home}
                result = stripe_call(
                    "checkout/sessions",
                    {
                        "mode": "subscription",
                        "customer": customer,
                        "line_items[0][price]": os.environ["STRIPE_PRICE_ID"],
                        "line_items[0][quantity]": 1,
                        "success_url": home + "&billing=success",
                        "cancel_url": home + "&billing=cancel",
                    },
                    f"tf-checkout-{org}-{int(time.time()) // 1800}",
                )
            elif not customer:
                raise HTTPException(409, "Start checkout first.")
            elif action == "portal":
                result = stripe_call(
                    "billing_portal/sessions",
                    {"customer": customer, "return_url": home},
                )
            else:
                sync(db, org, customer)
                return {"ok": True}
            audit(db, org, u.id, "opened Stripe " + action)
            return {"url": result["url"]}

    @app.post("/api/webhooks/stripe")
    async def webhook(req: Request):
        if not configured():
            raise HTTPException(503, "Billing unavailable")
        raw = await req.body()
        try:
            stripe.WebhookSignature.verify_header(
                raw.decode(),
                req.headers.get("stripe-signature", ""),
                os.environ["STRIPE_WEBHOOK_SECRET"],
                tolerance=300,
            )
            event = json.loads(raw)
        except (ValueError, stripe.SignatureVerificationError):
            raise HTTPException(400, "Invalid Stripe payload")
        return await run_in_threadpool(reconcile, engine, event)

    @app.patch(base + "/operations")
    def policy(org: int, body: Policy, req: Request):
        with session(req, org, ["owner"]) as (db, u):
            if body.sso and (not issuer or u.issuer != issuer):
                raise HTTPException(
                    409, "Sign in as an SSO owner before enforcing SSO."
                )
            sql(
                db,
                "update accounts set retention=:r,sso=:s where org_id=:o",
                o=org,
                r=body.retention,
                s=body.sso,
            )
            audit(
                db,
                org,
                u.id,
                f"set notice retention to {body.retention} days and SSO enforcement to {body.sso}",
            )
            return body

    @app.get(base + "/audit.csv")
    def export(org: int, req: Request):
        with session(req, org, ["owner"]) as (db, u):
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["event", "time", "actor_id", "action", "project_id"])
            writer.writerows(
                sql(
                    db,
                    "select id,created_at,actor_id,action,project_id from events where org_id=:o order by id",
                    o=org,
                )
            )
            audit(db, org, u.id, "exported audit history")
            return Response(
                buf.getvalue(),
                media_type="text/csv",
                headers={
                    "Content-Disposition": "attachment; filename=tenantforge-audit.csv"
                },
            )

    @app.get("/api/ready")
    def ready():
        with engine.connect() as db:
            if (
                sql(
                    db,
                    "select not (rolsuper or rolbypassrls) from pg_roles where rolname=current_user",
                ).scalar()
                and sql(
                    db, "select to_regclass('public.accounts') is not null"
                ).scalar()
            ):
                return {"ready": True}
            raise HTTPException(503, "Database configuration invalid")
