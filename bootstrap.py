"""Migration-only ECS container. Runtime never receives the owner password."""

import os
import psycopg
from psycopg import sql
from alembic import command
from alembic.config import Config

with psycopg.connect(
    host=os.environ["PG_HOST"],
    user="tf_owner",
    password=os.environ["PG_OWNER_PASSWORD"],
    dbname="tenantforge",
    sslmode="require",
    autocommit=True,
) as db:
    db.execute("select pg_advisory_lock(1948221)")
    if not db.execute("select 1 from pg_roles where rolname='tf_app'").fetchone():
        db.execute(
            sql.SQL(
                "CREATE ROLE tf_app LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD {}"
            ).format(sql.Literal(os.environ["PG_PASS"]))
        )
    command.upgrade(Config("alembic.ini"), "head")
