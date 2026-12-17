from sqlalchemy import text
from app.delivery import enqueue


def reviewers(db, p):
    role = None if p.steps == 1 else ("admin" if p.stage == 1 else "owner")
    return (
        db.execute(
            text("""select user_id from memberships where org_id=:org and active
 and role in ('admin','owner') and role=coalesce(:r,role) and user_id<>:author
 and user_id is distinct from :first"""),
            dict(org=p.org_id, r=role, author=p.creator_id, first=p.first_reviewer),
        )
        .scalars()
        .all()
    )


def notify(db, p, uid, message, review=False):
    user = db.execute(
        text("""select email,email_enabled from users join memberships on user_id=users.id
 where active and org_id=:o and user_id=:u"""),
        dict(o=p.org_id, u=uid),
    ).first()
    if not user:
        return
    body = f"Request #{p.id} · {p.title} — {message}"
    db.execute(
        text("insert into notices(org_id,user_id,body) values(:o,:u,:b)"),
        dict(o=p.org_id, u=uid, b=body),
    )
    if user.email_enabled:
        enqueue(db, user.email, "TenantForge project update", body, p.org_id, p.id, uid)
        if review:
            enqueue(
                db,
                user.email,
                "Reminder: request awaiting review",
                body,
                p.org_id,
                p.id,
                uid,
                p.stage,
            )


def route(db, p):
    for uid in reviewers(db, p):
        notify(
            db, p, uid, f"Your review is needed (step {p.stage} of {p.steps}).", True
        )
