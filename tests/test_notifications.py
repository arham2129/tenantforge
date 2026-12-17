from app import delivery
from app.main import engine, query
from tests.helpers import (
    admin,
    project,
    review_team,
)


def test_delivery(monkeypatch):
    a, b, c, p = review_team()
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
