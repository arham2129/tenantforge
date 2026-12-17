from app import main
from app.main import engine, query
from tests.helpers import (
    admin,
    project,
    review_team,
)


def test_chain():
    a, b, c, p = review_team()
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
    a, b, c, p = review_team()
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
