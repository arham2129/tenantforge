import json
import secrets

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.delivery import cipher
from app.main import app, engine, query
from app.settings import url

assert (
    engine.url.database == "tenantforge_test"
    and create_engine(url(True)).url.database == "tenantforge_test"
)
admin = create_engine(url(True))


def code_for(email, kind="verification"):
    with admin.begin() as db:
        for payload in query(db, "select payload from mail order by id desc").scalars():
            recipient, subject, body = json.loads(cipher.decrypt(bytes(payload)))
            if recipient == email and kind in subject:
                return body.splitlines()[-1]
    raise AssertionError("No matching mail")


def account():
    c = TestClient(app, headers={"X-TenantForge": "1"})
    c.info = {
        "name": "Case",
        "email": secrets.token_hex(8) + "@example.com",
        "password": "demo-password-123",
    }
    r = c.post("/api/auth/register", json=c.info)
    assert r.status_code == 201, r.text
    assert c.get("/api/me").status_code == 401
    token = code_for(c.info["email"])
    v = c.post("/api/auth/verify", json={"token": token})
    assert v.is_success, v.text
    c.uid = v.json()["id"]
    return c


def org(c):
    r = c.post("/api/organizations", json={"name": "Studio"})
    assert r.status_code == 201, r.text
    c.oid = r.json()["id"]
    return "/api/organizations/" + str(c.oid)


def invite(a, b, path, role="member"):
    r = a.post(path + "/invitations", json={"email": b.info["email"], "role": role})
    assert r.status_code == 201, r.text
    return r.json()


accept = "/api/invitations/accept"
project = {"title": "Pilot", "rationale": "Research"}


def review_team():
    a, b, c = account(), account(), account()
    p = org(a)
    assert b.post(accept, json=invite(a, b, p, "admin")).is_success
    assert c.post(accept, json=invite(a, c, p)).is_success
    assert c.post(p + "/workflows", json={"threshold": 1}).status_code == 403
    assert a.post(p + "/workflows", json={"threshold": 500}).is_success
    return a, b, c, p
