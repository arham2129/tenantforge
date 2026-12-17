"""Transactional encrypted outbox with a private local mail sink."""

import json, os, smtplib, ssl, asyncio, logging
from email.message import EmailMessage
from pathlib import Path
from contextlib import asynccontextmanager
from cryptography.fernet import Fernet
from sqlalchemy import text

root = Path(".local") / ("test" if os.getenv("TF_TEST") == "1" else "dev")
root.mkdir(exist_ok=True, parents=True)
key = os.getenv("TF_MAIL_KEY")
if not key:
    if os.getenv("TF_SECURE") == "1":
        raise RuntimeError("Set TF_MAIL_KEY for HTTPS")
    file = root / "mail.key"
    if not file.exists():
        file.write_bytes(Fernet.generate_key())
    key = file.read_bytes()
cipher = Fernet(key)


def enqueue(db, email, subject, body, org=None, pid=None, recipient=None, stage=None):
    payload = cipher.encrypt(json.dumps([email, subject, body]).encode())
    db.execute(
        text("""insert into mail(payload,org_id,project_id,recipient,stage,available)
 values(:p,:o,:i,:u,:s,now()+case when cast(:s as int) is null then interval '0' else interval '24 hours' end)"""),
        dict(p=payload, o=org, i=pid, u=recipient, s=stage),
    )


def send(mid, email, subject, body):
    if os.getenv("TF_TEST") == "1" or not os.getenv("SMTP_HOST"):
        if os.getenv("TF_SECURE") == "1":
            raise RuntimeError("SMTP required")
        folder = root / "mail"
        folder.mkdir(exist_ok=True)
        (folder / f"{mid}.txt").write_text(
            f"To: {email}\nSubject: {subject}\n\n{body}", encoding="utf8"
        )
        return
    msg = EmailMessage()
    msg["To"] = email
    msg["From"] = os.environ["SMTP_FROM"]
    msg["Subject"] = subject
    msg["Message-ID"] = f"<tf-{mid}@{msg['From'].addresses[0].domain}>"
    msg.set_content(body)
    with smtplib.SMTP_SSL(
        os.environ["SMTP_HOST"],
        int(os.getenv("SMTP_PORT", "465")),
        context=ssl.create_default_context(),
        timeout=8,
    ) as client:
        client.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        client.send_message(msg)


def dispatch(engine):
    with engine.begin() as db:
        job = (
            db.execute(
                text(
                    "select * from mail where available<=now() and attempts<6 order by available,id limit 1 for update skip locked"
                )
            )
            .mappings()
            .first()
        )
        if not job:
            return False
        valid = True
        if job.recipient:
            db.execute(
                text(
                    "select set_config('tf.org',:o,true),set_config('tf.uid',:u,true)"
                ),
                dict(o=str(job.org_id), u=str(job.recipient)),
            )
            valid = db.execute(
                text("""select 1 from memberships m join projects p using(org_id)
   where m.user_id=:recipient and m.active and m.email_enabled and p.id=:project_id and
   (cast(:stage as int) is null or (p.status='pending' and p.stage=:stage and
   (case when p.steps=1 then m.role in ('admin','owner') when p.stage=1 then m.role='admin' else m.role='owner' end)))"""),
                dict(job),
            ).scalar()
        if valid:
            try:
                send(job.id, *json.loads(cipher.decrypt(bytes(job.payload))))
            except Exception:
                logging.warning("Delivery %s deferred", job.id)
                db.execute(
                    text(
                        "update mail set attempts=attempts+1,available=now()+interval '30 seconds'*power(2,attempts) where id=:i"
                    ),
                    dict(i=job.id),
                )
                return True
        db.execute(text("delete from mail where id=:i"), dict(i=job.id))
        return True


def expire(engine):
    with engine.begin() as db:
        db.execute(text("select set_config('tf.cleanup','yes',true)"))
        for org in db.execute(text("select org_id from accounts")).scalars().all():
            db.execute(text("select set_config('tf.org',:o,true)"), dict(o=str(org)))
            db.execute(
                text(
                    "delete from notices where org_id=:o and created_at<now()-interval '1 day'*(select retention from accounts where org_id=:o)"
                ),
                dict(o=org),
            )
        db.execute(text("delete from sessions where expires<now()"))
        db.execute(text("delete from auth_codes where expires<now()"))
        pending, failed = db.execute(
            text(
                "select count(*),count(*) filter(where attempts>=6) from mail where available<=now()"
            )
        ).one()
        logging.info("mail_due=%s mail_failed=%s", pending, failed)
        if failed or pending > 100:
            logging.warning("QUEUE_ALARM pending=%s failed=%s", pending, failed)


def lifespan_for(engine):
    @asynccontextmanager
    async def lifespan(app):
        async def worker():
            due = 0
            while True:
                try:
                    if asyncio.get_running_loop().time() >= due:
                        due = asyncio.get_running_loop().time() + 300
                        await asyncio.to_thread(expire, engine)
                    if await asyncio.to_thread(dispatch, engine):
                        continue
                except Exception:
                    logging.exception("Outbox unavailable")
                await asyncio.sleep(1)

        if os.getenv("TF_API_ONLY") == "1":
            yield
            return
        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return lifespan
