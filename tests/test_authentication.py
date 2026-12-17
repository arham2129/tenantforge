import secrets

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app import main
from app.main import app, cookie
from tests.helpers import (
    account,
    code_for,
)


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
