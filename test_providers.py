import os, time, secrets
from unittest.mock import MagicMock
from urllib.parse import urlparse, parse_qs

os.environ["TF_TEST"] = "1"
import main, delivery
from fastapi.testclient import TestClient
from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware
from joserfc import jwt
from joserfc.jwk import RSAKey


def test_provider_flow(monkeypatch):
    assert main.engine.url.database == "tenantforge_test"
    issuer = "https://issuer.invalid"
    monkeypatch.setattr(main, "issuer", issuer)
    monkeypatch.setenv("OIDC_CALLBACK", "https://testserver/api/auth/callback")
    provider = main.OAuth().register(
        "test",
        client_id="local",
        client_secret="local-test",
        authorize_url=issuer + "/authorize",
        client_kwargs={
            "scope": "openid email profile",
            "code_challenge_method": "S256",
        },
    )
    monkeypatch.setattr(main, "provider", provider, raising=False)
    key = RSAKey.generate_key(2048, parameters={"kid": "local"})
    provider.server_metadata.update(
        issuer=issuer, jwks={"keys": [key.as_dict(private=False)]}
    )
    app = FastAPI()
    app.add_middleware(
        SessionMiddleware, secret_key=secrets.token_hex(32), https_only=True
    )
    app.get("/api/auth/sso")(main.sso)
    app.get("/api/auth/callback")(main.callback)
    c = TestClient(app, base_url="https://testserver", follow_redirects=False)
    start = c.get("/api/auth/sso")
    params = parse_qs(urlparse(start.headers["location"]).query)
    assert params["code_challenge_method"] == ["S256"]

    async def exchange(**kw):
        assert kw["code_verifier"]
        now = int(time.time())
        claims = dict(
            iss=issuer,
            aud="local",
            sub=secrets.token_hex(),
            iat=now,
            exp=now + 90,
            nonce=params["nonce"][0],
            email_verified=True,
            email=secrets.token_hex(10) + "@example.com",
        )
        return {
            "access_token": "local",
            "id_token": jwt.encode({"alg": "RS256", "kid": "local"}, claims, key),
        }

    monkeypatch.setattr(provider, "fetch_access_token", exchange)
    path = "/api/auth/callback?code=test&state=" + params["state"][0]
    assert c.get(path).status_code == 303
    assert main.cookie in c.cookies
    assert c.get(path).status_code == 401


def test_smtp_transport(monkeypatch):
    mock = MagicMock()
    monkeypatch.setattr(delivery.smtplib, "SMTP_SSL", mock)
    for k, v in dict(
        TF_TEST="0",
        SMTP_HOST="smtp.invalid",
        SMTP_FROM="noreply@example.com",
        SMTP_USER="local",
        SMTP_PASSWORD="test",
    ).items():
        monkeypatch.setenv(k, v)
    delivery.send(154, "user@example.com", "Subject", "Example")
    client = mock.return_value.__enter__.return_value
    client.login.assert_called_once_with("local", "test")
    msg = client.send_message.call_args.args[0]
    assert (
        str(msg["To"]) == "user@example.com"
        and str(msg["Message-ID"]) == "<tf-154@example.com>"
    )
