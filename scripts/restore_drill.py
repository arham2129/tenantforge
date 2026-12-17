"""Rehearse a logical data restore using only a dedicated local test database."""

import os, secrets, subprocess, sys
from sqlalchemy.engine import make_url
from app.settings import url
import psycopg
from psycopg import sql


def connect(dsn, db):
    return psycopg.connect(
        dsn.set(drivername="postgresql", database=db).render_as_string(
            hide_password=False
        ),
        autocommit=True,
    )


def drill():
    os.environ["TF_TEST"] = "1"
    owner = make_url(url(True))
    app = make_url(url())
    if (
        any(
            d.host not in ("127.0.0.1", "localhost") or d.database != "tenantforge_test"
            for d in [owner, app]
        )
        or owner.port != app.port
    ):
        raise RuntimeError("Only local test databases are allowed")
    name = "tf_restore_" + secrets.token_hex(8)
    tables = "users organizations memberships projects events invitations workflows accounts metering notices receipts".split()
    tables.insert(tables.index("projects"), tables.pop(tables.index("workflows")))
    snapshot = {}
    with connect(owner, owner.database) as src, src.transaction():
        src.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for table in tables:
            with src.cursor().copy(
                sql.SQL("COPY {} TO STDOUT WITH BINARY").format(sql.Identifier(table))
            ) as cp:
                data = b"".join(cp)
            snapshot[table] = (
                data,
                src.execute(
                    sql.SQL("select count(*) from {}").format(sql.Identifier(table))
                ).fetchone()[0],
            )
    with connect(owner, "postgres") as ctl:
        ctl.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            env = dict(
                os.environ,
                MIGRATION_URL=owner.set(database=name).render_as_string(
                    hide_password=False
                ),
            )
            subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"],
                check=True,
                env=env,
            )
            with connect(owner, name) as dst, dst.transaction():
                for table, (payload, count) in snapshot.items():
                    with dst.cursor().copy(
                        sql.SQL("COPY {} FROM STDIN WITH BINARY").format(
                            sql.Identifier(table)
                        )
                    ) as cp:
                        cp.write(payload)
                    assert (
                        dst.execute(
                            sql.SQL("select count(*) from {}").format(
                                sql.Identifier(table)
                            )
                        ).fetchone()[0]
                        == count
                    )
                    seq = (
                        dst.execute(
                            "select pg_get_serial_sequence(%s,'id')", (table,)
                        ).fetchone()[0]
                        if table
                        in (
                            "users",
                            "organizations",
                            "projects",
                            "events",
                            "workflows",
                            "notices",
                            "invitations",
                        )
                        else None
                    )
                    if seq and count:
                        dst.execute(
                            sql.SQL("select setval(%s,max(id)) from {}").format(
                                sql.Identifier(table)
                            ),
                            (seq,),
                        )
                samples = dst.execute(
                    "select org_id,min(creator_id) from projects group by org_id limit 2"
                ).fetchall()
                assert len(samples) == 2
            with connect(app, name) as test:
                assert not test.execute("select id from projects").fetchall()
                for org, uid in samples:
                    with test.transaction():
                        test.execute(
                            "select set_config('tf.uid',%s,true),set_config('tf.org',%s,true)",
                            (str(uid), str(org)),
                        )
                        assert test.execute(
                            "select distinct org_id from projects"
                        ).fetchall() == [(org,)]
            print("Restored", len(snapshot), "tables and checked two tenant boundaries")
        finally:
            ctl.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


if __name__ == "__main__":
    drill()
