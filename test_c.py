from test_api import (
    account,
    org,
    admin,
    query,
    invite,
    accept,
    project,
    code_for,
    engine,
    app,
    cookie,
)
import pytest, secrets
import delivery, main
from fastapi.testclient import TestClient
from starlette.requests import Request


def setup():
    a, b, c = account(), account(), account()
    p = org(a)
    assert b.post(accept, json=invite(a, b, p, "admin")).is_success
    assert c.post(accept, json=invite(a, c, p)).is_success
    assert c.post(p + "/workflows", json={"threshold": 1}).status_code == 403
    assert a.post(p + "/workflows", json={"threshold": 500}).is_success
    return a, b, c, p


def test_chain():
    a, b, c, p = setup()
    pid = c.post(p + "/projects", json={**project, "budget": 500}).json()["id"]
    d = f"{p}/projects/{pid}/decision"
    assert a.post(p + "/workflows", json={"threshold": 0}).is_success
    yes = {"status": "approved"}
    assert a.post(d, json=yes).status_code == 403
    assert b.post(d, json=yes).json()["stage"] == 2
    assert b.post(d, json=yes).status_code == 403
    assert a.post(d, json=yes).json() == yes
    assert a.post(d, json=yes).status_code == 409
    assert c.post(p + "/projects", json={**project, "budget": 600}).is_success
    data = c.get(p + "/workspace").json()
    assert data["projects"][0]["steps"] == 1
    assert data["projects"][1]["steps"] == 2
    assert len(data["notifications"]) == 2
    assert len(a.get(p + "/workspace").json()["notifications"]) == 2
    assert c.post(p + "/notifications/read").is_success
    assert all(n["seen"] for n in c.get(p + "/workspace").json()["notifications"])
    assert not a.get(p + "/workspace").json()["notifications"][0]["seen"]
    with engine.begin() as db:
        main.scope(db, a.oid)
        query(db, "select set_config('tf.uid',:u,true)", u=str(c.uid))
        assert set(query(db, "select user_id from notices").scalars()) == {c.uid}


def test_decline_preferences():
    a, b, c, p = setup()
    assert not b.patch(p + "/preferences", json={"email_enabled": False}).json()[
        "email_enabled"
    ]
    assert a.post(p + "/projects", json={**project, "budget": 999}).status_code == 409
    pid = c.post(p + "/projects", json={**project, "budget": 999}).json()["id"]
    with admin.begin() as db:
        assert not query(db, "select id from mail where project_id=:p", p=pid).all()
    assert b.get(p + "/workspace").json()["notifications"]
    assert b.post(
        f"{p}/projects/{pid}/decision", json={"status": "declined"}
    ).is_success
    assert c.get(p + "/workspace").json()["projects"][0]["status"] == "declined"
    assert c.post(p + "/projects", json={**project, "budget": 499}).is_success
    assert c.get(p + "/workspace").json()["projects"][0]["steps"] == 1


def test_recovery():
    c = account()
    email = c.info["email"]
    assert (
        c.post("/api/auth/verify", json={"token": code_for(email)}).status_code == 400
    )
    assert c.post("/api/auth/forgot", json={"email": email}).is_success
    token = code_for(email, "reset")
    assert c.post("/api/auth/verify", json={"token": token}).status_code == 400
    new = {"token": token, "password": "changed-strong-password"}
    assert c.post("/api/auth/reset", json=new).is_success
    assert c.post("/api/auth/reset", json=new).status_code == 400
    assert c.get("/api/me").status_code == 401
    assert (
        c.post(
            "/api/auth/login", json={"email": email, "password": c.info["password"]}
        ).status_code
        == 401
    )
    assert c.post(
        "/api/auth/login", json={"email": email, "password": new["password"]}
    ).is_success
    assert c.post("/api/auth/logout-all").is_success
    assert c.get("/api/me").status_code == 401


def test_throttle():
    c = TestClient(app, headers={"X-TenantForge": "1"})
    email = secrets.token_hex(8) + "@example.com"
    for i in range(9):
        assert c.post("/api/auth/forgot", json={"email": email}).status_code == (
            200 if i < 8 else 429
        )


def test_ssos(monkeypatch):
    c = account()
    assert c.get("/api/auth/sso").status_code == 404
    monkeypatch.setattr(main, "issuer", "https://test.invalid")
    req = Request({"type": "http", "headers": []})
    info = dict(
        iss=main.issuer,
        sub=secrets.token_hex(8),
        email_verified=True,
        email=c.info["email"],
    )
    with pytest.raises(main.HTTPException) as e:
        main.external(req, info)
    assert e.value.status_code == 409
    info["email"] = secrets.token_hex(8) + "@example.com"
    assert main.external(req, info).status_code == 303
    assert cookie in main.external(req, info).headers["set-cookie"]
    with pytest.raises(main.HTTPException):
        main.external(req, {**info, "email_verified": False})


def test_delivery(monkeypatch):
    a, b, c, p = setup()
    pid = c.post(p + "/projects", json={**project, "budget": 500}).json()["id"]
    sent = []

    def fake(*args):
        sent.append(args)

    monkeypatch.setattr(delivery, "send", fake)
    with admin.begin() as db:
        query(
            db,
            "update mail set available=now()-interval '1 year' where project_id=:p and stage=1",
            p=pid,
        )
    assert delivery.dispatch(engine)
    assert sent[-1][1] == b.info["email"] and "Reminder" in sent[-1][2]
    d = f"{p}/projects/{pid}/decision"
    assert b.post(d, json={"status": "approved"}).is_success
    assert a.post(d, json={"status": "approved"}).is_success
    with admin.begin() as db:
        query(
            db,
            "update mail set available=now()-interval '1 year' where project_id=:p and stage=2",
            p=pid,
        )
    assert delivery.dispatch(engine)
    assert len(sent) == 1
    with admin.begin() as db:
        query(
            db,
            "update mail set available=now()-interval '1 year' where project_id=:p and recipient=:u",
            p=pid,
            u=a.uid,
        )

    def fail(*args):
        raise OSError()

    monkeypatch.setattr(delivery, "send", fail)
    assert delivery.dispatch(engine)
    with admin.begin() as db:
        assert (
            query(
                db,
                "select attempts from mail where project_id=:p and recipient=:u",
                p=pid,
                u=a.uid,
            ).scalar()
            == 1
        )
