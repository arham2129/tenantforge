import json, os
from pathlib import Path


def url(migrate=False):
    key = "MIGRATION_URL" if migrate else "DATABASE_URL"
    if os.getenv(key):
        return os.environ[key]
    role = "postgres" if migrate else "tf_app"
    pw = json.loads(Path(".local/database.json").read_text())[0 if migrate else 1]
    db = "tenantforge_test" if os.getenv("TF_TEST") == "1" else "tenantforge"
    return f"postgresql+psycopg://{role}:{pw}@127.0.0.1:55437/{db}"
