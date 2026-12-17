import hmac
import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException

from app import billing, delivery
from app.main import engine, query
from tests.helpers import accept, account, admin, invite, org, project


def test_billing(monkeypatch):
    a, b = account(), account()
    p = org(a)
    b.post(accept, json=invite(a, b, p))
    assert b.get(p + "/usage").status_code == 403
    assert b.get(p + "/audit.csv").status_code == 403
    assert a.post(p + "/billing/checkout").status_code == 503
    assert a.post(p + "/projects", json=project).is_success
    assert a.get(p + "/usage").json()["history"][0]["requests"] == 1
    customer = "cus_" + secrets.token_hex(8)
    secret = secrets.token_hex()
    for k, v in dict(
        STRIPE_SECRET_KEY="sk_test_fixture",
        STRIPE_WEBHOOK_SECRET=secret,
        STRIPE_PRICE_ID="price_fixture",
        APP_URL="https://example.org",
    ).items():
        monkeypatch.setenv(k, v)
    current = []

    def fake(path, data, *args, **kwargs):
        if path == "customers":
            return {"id": customer}
        if path == "subscriptions":
            return {"data": current}
        return {"url": "https://checkout.stripe.com/test"}

    monkeypatch.setattr(billing, "stripe_call", fake)
    assert b.post(p + "/billing/checkout").status_code == 403
    assert a.post(p + "/billing/checkout").is_success
    assert a.post(p + "/billing/portal").is_success

    def send(event_id, valid=True):
        raw = json.dumps(
            {
                "id": customer + event_id,
                "livemode": False,
                "type": "customer.subscription.updated",
                "data": {"object": {"customer": customer}},
            }
        )
        t = int(time.time())
        signature = hmac.digest(secret.encode(), f"{t}.{raw}".encode(), "sha256").hex()
        return a.post(
            "/api/webhooks/stripe",
            content=raw,
            headers={"stripe-signature": f"t={t},v1={signature if valid else 'bad'}"},
        )

    assert send("1", False).status_code == 400
    current.append(
        dict(
            id="sub_" + customer,
            customer=customer,
            status="active",
            items={
                "data": [
                    {
                        "price": {"id": "price_fixture"},
                        "current_period_end": int(time.time()) + 3600,
                    }
                ]
            },
        )
    )
    assert send("1").is_success
    assert send("1").json() == {"duplicate": True}
    assert a.get(p + "/usage").json()["plan"] == "Team"
    current.clear()

    def fail(*args, **kwargs):
        raise HTTPException(502)

    monkeypatch.setattr(billing, "stripe_call", fail)
    assert send("2").status_code == 502
    monkeypatch.setattr(billing, "stripe_call", fake)
    assert send("2").json() == {"ok": True}
    assert send("delayed").is_success
    assert a.get(p + "/usage").json()["plan"] == "Free"
    assert a.post(p + "/billing/sync").is_success


def test_capacity(monkeypatch):
    monkeypatch.setenv("FREE_SEATS", "2")
    a, b, c = account(), account(), account()
    p = org(a)
    invitations = [(x, invite(a, x, p)) for x in [b, c]]
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda pair: pair[0].post(accept, json=pair[1]).status_code, invitations
            )
        )
    assert sorted(results) == [200, 409]
    winner = [b, c][results.index(200)]
    loser = [b, c][results.index(409)]
    token = invitations[results.index(409)][1]
    assert a.patch(f"{p}/members/{winner.uid}", json={"role": "disabled"}).is_success
    assert loser.post(accept, json=token).is_success
    assert (
        a.patch(f"{p}/members/{winner.uid}", json={"role": "member"}).status_code == 409
    )


def test_operations():
    a, b = account(), account()
    p, q = org(a), org(b)
    assert a.get("/api/ready").is_success
    assert b.get(p + "/usage").status_code == 403
    assert (
        a.patch(p + "/operations", json={"retention": 30, "sso": True}).status_code
        == 409
    )
    assert a.patch(p + "/operations", json={"retention": 30, "sso": False}).is_success
    assert "retention" in a.get(p + "/audit.csv").text
    assert "retention" not in b.get(q + "/audit.csv").text
    with admin.begin() as db:
        for x in (a, b):
            query(
                db,
                "insert into notices(org_id,user_id,body,created_at) values(:o,:u,'old',now()-interval '45 days')",
                o=x.oid,
                u=x.uid,
            )
    delivery.expire(engine)
    assert not a.get(p + "/workspace").json()["notifications"]
    assert b.get(q + "/workspace").json()["notifications"]
    with engine.begin() as db:
        assert not query(db, "select * from accounts").all()
        assert not query(db, "select * from metering").all()
