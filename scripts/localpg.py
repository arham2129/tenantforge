"""Private PostgreSQL cluster for Windows development."""

import json, secrets, subprocess, sys, os
from pathlib import Path
import psycopg
from psycopg import sql

home = Path(".local").resolve()
home.mkdir(exist_ok=True)
data = home / "data"
config = home / "database.json"
binary = Path(
    os.environ.get("PG_BIN", "node_modules/@embedded-postgres/windows-x64/native/bin")
).resolve()


workspace_bin = Path(
    "../../work/node_modules/@embedded-postgres/windows-x64/native/bin"
).resolve()
if "PG_BIN" not in os.environ and not binary.exists() and workspace_bin.exists():
    binary = workspace_bin


def run(name, *args, check=True):
    return subprocess.run(
        [binary / (name + ".exe"), "-D", data, *args], check=check
    ).returncode


if "stop" in sys.argv:
    run("pg_ctl", "stop", "-m", "fast")
    sys.exit()
if not config.exists():
    config.write_text(json.dumps([secrets.token_hex(24) for _ in range(2)]))
admin, password = json.loads(config.read_text())
if not (data / "PG_VERSION").exists():
    pw = home / "pw"
    pw.write_text(admin)
    try:
        run(
            "initdb",
            "-U",
            "postgres",
            "--auth=scram-sha-256",
            "--encoding=UTF8",
            "--locale=C",
            "--pwfile",
            pw,
        )
    finally:
        pw.unlink()
if run("pg_ctl", "status", check=False):
    run("pg_ctl", "start", "-l", home / "pg.log", "-o", "-h 127.0.0.1 -p 55437", "-w")
with psycopg.connect(
    host="127.0.0.1",
    port=55437,
    user="postgres",
    password=admin,
    dbname="postgres",
    autocommit=True,
) as conn:
    if not conn.execute("select 1 from pg_roles where rolname='tf_app'").fetchone():
        conn.execute(
            sql.SQL(
                "CREATE ROLE tf_app LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD {}"
            ).format(sql.Literal(password))
        )
    for name in ["tenantforge", "tenantforge_test"]:
        if not conn.execute(
            "select 1 from pg_database where datname=%s", (name,)
        ).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
print("PostgreSQL ready")
