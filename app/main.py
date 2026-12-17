import os, secrets, hashlib
from contextlib import contextmanager
from typing import Literal
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, EmailStr, ConfigDict
from sqlalchemy import create_engine, text
from app.settings import url
from app import billing

engine = create_engine(url(), pool_pre_ping=True)
from app.reviews import notify, route, reviewers
from app.delivery import enqueue, lifespan_for

app = FastAPI(title="TenantForge", lifespan=lifespan_for(engine))
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_hex())
cookie = "tf_session"


@app.middleware("http")
async def protect(request: Request, call_next):
    if (
        request.method not in ("GET", "HEAD")
        and request.url.path != "/api/webhooks/stripe"
        and request.headers.get("x-tenantforge") != "1"
    ):
        return JSONResponse({"detail": "Missing request header"}, 403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path == "/":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
        )
    return response


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def query(db, sql, **kw):
    return db.execute(text(sql), kw)


def one(db, sql, **kw):
    return query(db, sql, **kw).mappings().first()


def rows(db, sql, **kw):
    return query(db, sql, **kw).mappings().all()


def require(condition, code=403, message="Access denied"):
    if not condition:
        raise HTTPException(code, message)


def scope(db, org):
    query(db, "select set_config('tf.org',:v,true)", v=str(org))


@contextmanager
def session(req, org=None, roles=None):
    with engine.begin() as db:
        user = one(
            db,
            "select u.id,email,name,u.issuer from users u join sessions s on s.user_id=u.id where digest=:d and expires>now() and u.verified",
            d=digest(req.cookies.get(cookie, "")),
        )
        require(user, 401, "Sign in again")
        query(db, "select set_config('tf.uid',:v,true)", v=str(user.id))
        if org is not None:
            scope(db, org)
            membership = one(
                db,
                "select role from memberships where org_id=:o and user_id=:u and active for share",
                o=org,
                u=user.id,
            )
            require(membership and (not roles or membership.role in roles))
            require(
                not billing.account(db, org).sso or (issuer and user.issuer == issuer),
                403,
                "SSO required",
            )

        yield db, user


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Body):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class Registration(Credentials):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


class Org(Body):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


class Invite(Body):
    email: EmailStr
    role: Literal["admin", "member"] = "member"


class Code(Body):
    token: str = Field(min_length=32, max_length=100)


class Change(Body):
    role: Literal["admin", "member", "disabled"]


class Project(Body):
    budget: int = Field(default=0, ge=0, le=1000000000)
    title: str = Field(max_length=100, pattern=r"\S")
    rationale: str = Field(max_length=600, pattern=r"\S")


class Decision(Body):
    status: Literal["approved", "declined"]


def login_session(db, uid, res, req):
    token = secrets.token_urlsafe(32)
    query(
        db,
        "delete from sessions where digest=:d",
        d=digest(req.cookies.get(cookie, "")),
    )
    query(
        db, "insert into sessions(digest,user_id) values(:d,:u)", d=digest(token), u=uid
    )
    res.set_cookie(
        cookie,
        token,
        max_age=43200,
        httponly=True,
        samesite="strict",
        secure=os.getenv("TF_SECURE") == "1",
    )
    return {"id": uid}


@app.get("/api/health")
def health():
    with engine.connect() as db:
        return {"ready": bool(query(db, "select 1 from users limit 0").returns_rows)}


class Address(Body):
    email: EmailStr


class Reset(Code):
    password: str = Field(min_length=12, max_length=128)


def limit(req, email):
    ip = req.client.host if req.client else "unknown"
    with engine.begin() as db:
        for name, maximum in [(ip, 100), (email.lower(), 8)]:
            hits = query(
                db,
                """insert into limits values(:k,1,now()+interval '10 minutes')
   on conflict(bucket) do update set hits=case when limits.deadline<=now() then 1 else limits.hits+1 end,
   deadline=case when limits.deadline<=now() then now()+interval '10 minutes' else limits.deadline end returning hits""",
                k=digest(req.url.path + "|" + name),
            ).scalar()
            require(hits <= maximum, 429, "Too many attempts. Try again in 10 minutes.")
        query(db, "delete from limits where deadline<now()")


def issue(db, uid, email, purpose):
    token = secrets.token_urlsafe(32)
    query(
        db,
        """insert into auth_codes(digest,user_id,purpose) values(:d,:u,:p)
 on conflict(user_id,purpose) do update set digest=excluded.digest,expires=excluded.expires""",
        d=digest(token),
        u=uid,
        p=purpose,
    )
    enqueue(
        db,
        email,
        "TenantForge " + purpose + " code",
        "Use this code within 30 minutes. If you did not request it, ignore this message.\n"
        + token,
    )


@app.post("/api/auth/register", status_code=201)
def register(body: Registration, req: Request):
    limit(req, body.email)
    with engine.begin() as db:
        uid = query(
            db,
            "insert into users(email,name,password_hash) values(:e,:n,:p) on conflict do nothing returning id",
            e=body.email.lower(),
            n=body.name.strip(),
            p=hasher.hash(body.password),
        ).scalar()
        require(uid, 409, "Email already registered. Sign in or reset your password.")
        issue(db, uid, body.email.lower(), "verification")
        return {"verify": True}


@app.post("/api/auth/login")
def login(body: Credentials, res: Response, req: Request):
    limit(req, body.email)
    with engine.begin() as db:
        user = one(
            db,
            "select id,password_hash,verified,issuer from users where email=:e for share",
            e=body.email.lower(),
        )
        try:
            hasher.verify(user.password_hash if user else dummy, body.password)
        except VerifyMismatchError:
            raise HTTPException(401, "Invalid credentials")
        require(user and not user.issuer, 401, "Invalid credentials")
        if not user.verified:
            issue(db, user.id, body.email.lower(), "verification")
            return {"verify": True}
        return login_session(db, user.id, res, req)


@app.post("/api/auth/forgot")
def forgot(body: Address, req: Request):
    limit(req, body.email)
    with engine.begin() as db:
        u = one(
            db,
            "select id,email from users where email=:e and issuer is null for share",
            e=body.email.lower(),
        )
        if u:
            issue(db, u.id, u.email, "reset")
    return {"ok": True}


def redeem(db, body, purpose):
    uid = query(
        db,
        "select user_id from auth_codes where digest=:d and purpose=:p",
        d=digest(body.token),
        p=purpose,
    ).scalar()
    require(uid, 400, "Invalid or expired code")
    query(db, "select id from users where id=:u for update", u=uid)
    require(
        query(
            db,
            "delete from auth_codes where digest=:d and expires>now()",
            d=digest(body.token),
        ).rowcount,
        400,
        "Invalid or expired code",
    )
    query(db, "delete from auth_codes where user_id=:u", u=uid)
    query(db, "delete from sessions where user_id=:u", u=uid)
    return uid


@app.post("/api/auth/verify")
def verify(body: Code, req: Request, res: Response):
    limit(req, body.token)
    with engine.begin() as db:
        uid = redeem(db, body, "verification")
        query(db, "update users set verified=true where id=:u", u=uid)
        return login_session(db, uid, res, req)


@app.post("/api/auth/reset")
def reset(body: Reset, req: Request):
    limit(req, body.token)
    with engine.begin() as db:
        uid = redeem(db, body, "reset")
        query(
            db,
            "update users set verified=true,password_hash=:p where id=:u",
            u=uid,
            p=hasher.hash(body.password),
        )
        return {"ok": True}


@app.post("/api/auth/logout-all")
def logout_all(req: Request, res: Response):
    with session(req) as (db, u):
        query(db, "delete from sessions where user_id=:u", u=u.id)
    res.delete_cookie(cookie)
    return {"ok": True}


from authlib.integrations.starlette_client import OAuth
from starlette.middleware.sessions import SessionMiddleware
from fastapi.responses import RedirectResponse

issuer = os.getenv("OIDC_ISSUER", "").rstrip("/")
if issuer:
    if not issuer.startswith("https://") or len(os.environ["TF_STATE_SECRET"]) < 32:
        raise RuntimeError("HTTPS issuer and strong state secret required")
    app.add_middleware(
        SessionMiddleware,
        secret_key=os.environ["TF_STATE_SECRET"],
        max_age=600,
        https_only=True,
        same_site="lax",
    )
    oauth = OAuth()
    provider = oauth.register(
        "sso",
        client_id=os.environ["OIDC_CLIENT_ID"],
        client_secret=os.environ["OIDC_CLIENT_SECRET"],
        server_metadata_url=issuer + "/.well-known/openid-configuration",
        client_kwargs={
            "scope": "openid email profile",
            "code_challenge_method": "S256",
        },
    )


@app.get("/api/auth/options")
def options():
    return {
        "sso": bool(issuer),
        "local": not os.getenv("SMTP_HOST") and os.getenv("TF_SECURE") != "1",
    }


@app.get("/api/auth/sso")
async def sso(req: Request):
    require(issuer, 404, "SSO unavailable")
    return await provider.authorize_redirect(
        req, os.environ["OIDC_CALLBACK"], nonce=secrets.token_urlsafe(32)
    )


@app.get("/api/auth/callback")
async def callback(req: Request):
    require(issuer, 404, "SSO unavailable")
    try:
        token = await provider.authorize_access_token(req)
        if not token.get("id_token"):
            raise ValueError("ID token required")
        info = token["userinfo"]
    except Exception:
        raise HTTPException(401, "Sign-in failed")
    return external(req, info)


def external(req, info):
    require(
        issuer
        and info.get("iss") == issuer
        and info.get("email_verified") is True
        and info.get("sub")
        and info.get("email"),
        403,
        "Verified identity required",
    )
    with engine.begin() as db:
        uid = query(
            db,
            "select id from users where issuer=:i and subject=:s",
            i=issuer,
            s=info["sub"],
        ).scalar()
        if not uid:
            uid = query(
                db,
                "insert into users(email,name,password_hash,verified,issuer,subject) values(:e,:n,:h,true,:i,:s) on conflict do nothing returning id",
                e=info["email"].lower(),
                n=info.get("name") or info["email"],
                h=hasher.hash(secrets.token_urlsafe()),
                i=issuer,
                s=info["sub"],
            ).scalar()
        require(uid, 409, "Use the existing account sign-in method")
        res = RedirectResponse("/", 303)
        login_session(db, uid, res, req)
        return res


@app.post("/api/auth/logout")
def logout(req: Request, res: Response):
    with engine.begin() as db:
        query(
            db,
            "delete from sessions where digest=:d",
            d=digest(req.cookies.get(cookie, "")),
        )
    res.delete_cookie(cookie)
    return {"ok": True}


@app.get("/api/me")
def me(req: Request):
    with session(req) as (db, u):
        return {
            **u,
            "organizations": rows(
                db,
                "select o.id,o.name,m.role from memberships m join organizations o on o.id=m.org_id where user_id=:u and active order by o.id",
                u=u.id,
            ),
        }


def audit(db, o, u, action, p=None):
    query(
        db,
        "insert into events(org_id,actor_id,action,project_id) values(:o,:u,:a,:p)",
        o=o,
        u=u,
        a=action,
        p=p,
    )


@app.post("/api/organizations", status_code=201)
def create(body: Org, req: Request):
    with session(req) as (db, u):
        oid = query(db, "select nextval('organizations_id_seq')").scalar()
        scope(db, oid)
        query(db, "insert into organizations values(:o,:n)", o=oid, n=body.name.strip())
        query(db, "insert into memberships values(:o,:u,'owner',true)", o=oid, u=u.id)
        query(db, "insert into accounts(org_id) values(:o)", o=oid)
        audit(db, oid, u.id, "created the workspace")
        return {"id": oid}


base = "/api/organizations/{org}"
managers = ("owner", "admin")


@app.get(base + "/workspace")
def workspace(org: int, req: Request):
    with session(req, org) as (db, u):
        return {
            "policy": one(
                db,
                "select id,threshold from workflows where org_id=:o order by id desc limit 1",
                o=org,
            ),
            "notifications": rows(
                db,
                "select id,body,seen,created_at from notices where org_id=:o and user_id=:u order by id desc limit 50",
                o=org,
                u=u.id,
            ),
            "email_enabled": query(
                db,
                "select email_enabled from memberships where user_id=:u and org_id=:o",
                o=org,
                u=u.id,
            ).scalar(),
            "projects": rows(
                db,
                """select p.*, u.name, history.decisions
                   from projects p join users u on u.id=p.creator_id
                   left join (
                       select e.org_id, e.project_id,
                              json_agg(json_build_object('name', reviewer.name,
                                  'at', e.created_at) order by e.id) as decisions
                       from events e join users reviewer on reviewer.id=e.actor_id
                       where e.org_id=:o and e.action in
                         ('approved the first step for','approved','declined')
                       group by e.org_id, e.project_id
                   ) history on history.org_id=p.org_id and history.project_id=p.id
                   where p.org_id=:o order by p.id desc""",
                o=org,
            ),
            "events": rows(
                db,
                "select e.*,u.name,p.title from events e join users u on u.id=e.actor_id left join projects p on p.id=e.project_id where e.org_id=:o order by e.id desc limit 15",
                o=org,
            ),
            "members": rows(
                db,
                "select user_id,name,role,active from memberships join users on users.id=user_id where org_id=:o order by user_id",
                o=org,
            ),
        }


@app.post(base + "/invitations", status_code=201)
def invite(org: int, body: Invite, req: Request):
    with session(req, org, ["owner"]) as (db, u):
        token = secrets.token_urlsafe(32)
        query(
            db,
            "update invitations set used=true where org_id=:o and email=:e",
            o=org,
            e=body.email.lower(),
        )
        query(
            db,
            "insert into invitations(org_id,email,role,digest) values(:o,:e,:r,:d)",
            o=org,
            e=body.email.lower(),
            r=body.role,
            d=digest(token),
        )
        enqueue(
            db,
            body.email.lower(),
            "TenantForge invitation",
            "Join with this code within 48 hours:\n" + token,
        )
        audit(db, org, u.id, "issued an invitation")
        return {"token": token}


@app.post("/api/invitations/accept")
def accept(body: Code, req: Request):
    with session(req) as (db, u):
        d = digest(body.token)
        query(db, "select set_config('tf.invite',:v,true)", v=d)
        inv = one(
            db,
            "select org_id,role from invitations where digest=:d and email=:e",
            d=d,
            e=u.email,
        )
        require(inv, 404, "Invalid invitation")
        scope(db, inv.org_id)
        billing.reserve(db, inv.org_id, u.id)
        require(
            not billing.account(db, inv.org_id).sso or (issuer and u.issuer == issuer),
            403,
            "SSO required",
        )
        require(
            query(
                db,
                "update invitations set used=true where digest=:d and not used and expires>now()",
                d=d,
            ).rowcount,
            409,
            "Invitation expired or used",
        )
        require(
            query(
                db,
                "insert into memberships values(:o,:u,:r,true) on conflict(org_id,user_id) do update set active=true,role=excluded.role where not memberships.active",
                o=inv.org_id,
                u=u.id,
                r=inv.role,
            ).rowcount,
            409,
            "Already a member",
        )
        audit(db, inv.org_id, u.id, "joined the workspace")
        return {"id": inv.org_id}


@app.patch(base + "/members/{uid}")
def change(org: int, uid: int, body: Change, req: Request):
    with session(req, org, ["owner"]) as (db, u):
        require(uid != u.id)
        if body.role != "disabled":
            billing.reserve(db, org, uid)
        require(
            query(
                db,
                "update memberships set active=:a,role=case when :a then :r else role end where org_id=:o and user_id=:i and role!='owner'",
                a=body.role != "disabled",
                r=body.role,
                o=org,
                i=uid,
            ).rowcount,
            404,
            "Member unavailable",
        )
        query(
            db,
            "update invitations set used=true where org_id=:o and email=(select email from users where id=:i)",
            o=org,
            i=uid,
        )
        audit(db, org, u.id, f"set member #{uid} to {body.role}")
        return {"ok": True}


class Rule(Body):
    threshold: int = Field(ge=0, le=1000000000)


class Prefs(Body):
    email_enabled: bool


@app.post(base + "/workflows", status_code=201)
def publish(org: int, body: Rule, req: Request):
    with session(req, org, ["owner"]) as (db, u):
        version = query(
            db,
            "insert into workflows(org_id,threshold) values(:o,:t) returning id",
            o=org,
            t=body.threshold,
        ).scalar()
        audit(db, org, u.id, f"published review policy #{version}")
        return {"id": version}


@app.patch(base + "/preferences")
def preferences(org: int, body: Prefs, req: Request):
    with session(req, org) as (db, u):
        query(
            db,
            "update memberships set email_enabled=:v where org_id=:o and user_id=:u",
            v=body.email_enabled,
            o=org,
            u=u.id,
        )
        return body


@app.post(base + "/notifications/read")
def mark_read(org: int, req: Request):
    with session(req, org) as (db, u):
        query(
            db,
            "update notices set seen=true where org_id=:o and user_id=:u",
            o=org,
            u=u.id,
        )
        return {"ok": True}


@app.post(base + "/projects", status_code=201)
def submit(org: int, body: Project, req: Request):
    with session(req, org) as (db, u):
        policy = one(
            db,
            "select id,threshold from workflows where org_id=:o order by id desc limit 1",
            o=org,
        )
        steps = (
            2 if policy and policy.threshold and body.budget >= policy.threshold else 1
        )
        if steps == 2:
            roles = set(
                query(
                    db,
                    "select role from memberships where org_id=:o and active and user_id<>:u",
                    o=org,
                    u=u.id,
                ).scalars()
            )
            require(
                {"owner", "admin"} <= roles,
                409,
                "This budget requires a separate admin and owner. Ask the owner to check team roles.",
            )
        p = one(
            db,
            "insert into projects(org_id,creator_id,title,rationale,budget,steps,workflow) values(:o,:u,:t,:r,:b,:s,:w) returning *",
            o=org,
            u=u.id,
            t=body.title.strip(),
            r=body.rationale.strip(),
            b=body.budget,
            s=steps,
            w=policy.id if policy else None,
        )
        billing.meter(db, org)
        audit(db, org, u.id, "submitted", p.id)
        route(db, p)
        return {"id": p.id}


@app.post(base + "/projects/{pid}/decision")
def decide(org: int, pid: int, body: Decision, req: Request):
    with session(req, org, managers) as (db, u):
        p = one(
            db,
            "select * from projects where org_id=:o and id=:p for update",
            o=org,
            p=pid,
        )
        require(p, 404, "Project unavailable")
        require(p.status == "pending", 409, "Already reviewed. Refresh the queue.")
        require(u.id in reviewers(db, p), 403, "Another reviewer must decide")
        if p.stage < p.steps and body.status == "approved":
            p = one(
                db,
                "update projects set stage=stage+1,first_reviewer=:u where id=:p and org_id=:o returning *",
                o=org,
                p=pid,
                u=u.id,
            )
            audit(db, org, u.id, "approved the first step for", pid)
            notify(db, p, p.creator_id, "Admin approved. Awaiting the owner.")
            route(db, p)
            return {"status": "pending", "stage": p.stage}
        query(
            db,
            "update projects set status=:s where id=:p and org_id=:o",
            s=body.status,
            p=pid,
            o=org,
        )
        audit(db, org, u.id, body.status, pid)
        notify(db, p, p.creator_id, "Your request was " + body.status + ".")
        return body


billing.install(app, base, session, engine, audit, issuer)
