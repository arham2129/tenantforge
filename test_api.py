import os

os.environ["TF_TEST"] = "1"
import secrets
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError
from sqlalchemy import create_engine
from main import app, engine, query, scope, digest, cookie
from settings import url

assert (
    engine.url.database == "tenantforge_test"
    and create_engine(url(True)).url.database == "tenantforge_test"
)
admin = create_engine(url(True))


from delivery import cipher
import json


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


def test_auth():
    c = account()
    assert c.get("/api/me").json()["organizations"] == []
    assert c.post("/api/auth/register", json=c.info).status_code == 409
    old = c.cookies[cookie]
    assert c.post("/api/auth/logout").is_success
    assert c.get("/api/me", headers={"Cookie": f"{cookie}={old}"}).status_code == 401
    data = {k: v for k, v in c.info.items() if k != "name"}
    assert (
        c.post(
            "/api/auth/login", json={**data, "password": "bad-password-123"}
        ).status_code
        == 401
    )
    assert c.post("/api/auth/login", json=data).is_success
    assert c.cookies[cookie] != old
    with admin.begin() as db:
        query(db, "update sessions set expires=now() where user_id=:i", i=c.uid)
    assert c.get("/api/me").status_code == 401
    assert TestClient(app).post("/api/auth/login", json=data).status_code == 403
    assert c.get("/api/demo").status_code == 404


def test_workflow():
    a, b = account(), account()
    p = org(a)
    assert a.get("/api/me").json()["organizations"][0]["role"] == "owner"
    assert (
        b.get(p + "/workspace", headers={"X-Demo-User": str(a.uid)}).status_code == 403
    )
    token = invite(a, b, p)
    assert a.post(accept, json=token).status_code == 404
    assert b.post(accept, json=token).is_success
    assert b.post(accept, json=token).status_code == 409
    assert (
        b.post(p + "/invitations", json={"email": a.info["email"]}).status_code == 403
    )
    pid = b.post(p + "/projects", json=project).json()["id"]
    route = f"{p}/projects/{pid}/decision"
    decision = {"status": "approved"}
    assert b.post(route, json=decision).status_code == 403
    target = p + "/members/" + str(b.uid)
    assert b.patch(target, json={"role": "admin"}).status_code == 403
    assert a.patch(target, json={"role": "admin"}).is_success
    assert b.post(route, json=decision).status_code == 403
    with ThreadPoolExecutor(2) as pool:
        assert sorted(
            pool.map(lambda _: a.post(route, json=decision).status_code, range(2))
        ) == [200, 409]
    assert [e["action"] for e in a.get(p + "/workspace").json()["events"]].count(
        "approved"
    ) == 1
    pid = a.post(p + "/projects", json=project).json()["id"]
    assert b.post(
        f"{p}/projects/{pid}/decision", json={"status": "declined"}
    ).is_success
    assert (
        a.patch(p + "/members/" + str(a.uid), json={"role": "disabled"}).status_code
        == 403
    )
    assert a.patch(target, json={"role": "disabled"}).is_success
    assert b.get(p + "/workspace").status_code == 403
    assert b.get("/api/me").json()["organizations"] == []
    assert a.patch(target, json={"role": "member"}).is_success
    assert b.get(p + "/workspace").is_success


def test_invites():
    a, b = account(), account()
    p = org(a)
    old = invite(a, b, p)
    new = invite(a, b, p, "admin")
    assert b.post(accept, json=old).status_code == 409
    with admin.begin() as db:
        query(
            db,
            "update invitations set expires=now() where digest=:d",
            d=digest(new["token"]),
        )
    assert b.post(accept, json=new).status_code == 409
    assert b.post(accept, json=invite(a, b, p, "admin")).is_success
    assert b.get("/api/me").json()["organizations"][0]["role"] == "admin"


def test_rls():
    a, b = account(), account()
    p, q = org(a), org(b)
    for c, path in [(a, p), (b, q)]:
        assert c.post(path + "/projects", json=project).is_success
        assert (
            c.post(path + "/projects", json={**project, "title": "  "}).status_code
            == 422
        )
        invite(c, c, path)
    assert len(a.get(p + "/workspace").json()["projects"]) == 1
    assert a.get(q + "/workspace").status_code == 403
    with engine.connect() as db:
        with db.begin():
            assert not query(
                db,
                "select rolsuper or rolbypassrls from pg_roles where rolname=current_user",
            ).scalar()
            query(db, "select set_config('tf.uid',:v,true)", v=str(a.uid))
            scope(db, a.oid)
            for table in [
                "memberships",
                "events",
                "invitations",
                "projects",
                "organizations",
            ]:
                col = "id" if table == "organizations" else "org_id"
                assert set(query(db, f"select {col} from {table}").scalars()) == {a.oid}
            assert not query(
                db, "update projects set status='approved' where org_id=:o", o=b.oid
            ).rowcount
        with db.begin():
            assert not query(db, "select * from projects").all()
        with pytest.raises(DBAPIError, match="row-level security"), db.begin():
            query(db, "select set_config('tf.uid',:v,true)", v=str(a.uid))
            scope(db, a.oid)
            query(
                db,
                "insert into projects(org_id,creator_id,title,rationale) values(:o,:u,'test','test')",
                o=b.oid,
                u=b.uid,
            )


def test_multiple_workspaces():
    a, b = account(), account()
    first = org(a)
    second = org(a)
    other = org(b)
    assert a.post(first + "/projects", json=project).is_success
    assert a.get(second + "/workspace").json()["projects"] == []
    assert len(a.get("/api/me").json()["organizations"]) == 2
    assert a.post(other + "/projects", json=project).status_code == 403
    assert (
        a.post(second + "/projects", json={**project, "org_id": b.oid}).status_code
        == 422
    )
    assert (
        a.post(
            second + "/invitations", json={"email": b.info["email"], "role": "owner"}
        ).status_code
        == 422
    )
    assert b.get(first + "/workspace").status_code == 403


def test_credentials():
    c = account()
    assert c.get("/api/health").json()["ready"]
    assert (
        "HttpOnly"
        in c.post(
            "/api/auth/login", json={k: v for k, v in c.info.items() if k != "name"}
        ).headers["set-cookie"]
    )
    with admin.begin() as db:
        stored = query(
            db, "select password_hash from users where id=:id", id=c.uid
        ).scalar()
        assert stored.startswith("$argon2id$") and c.info["password"] not in stored
        assert query(
            db, "select digest from sessions where user_id=:id", id=c.uid
        ).scalar() == digest(c.cookies[cookie])
    assert (
        c.post("/api/auth/register", json={**c.info, "password": "weak"}).status_code
        == 422
    )
