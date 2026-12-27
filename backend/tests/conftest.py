"""Tests delete rows across every company, so they never use the app's own database or search index."""
import os
import secrets

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

_url = os.environ["DATABASE_URL"]
_name = conninfo_to_dict(_url)["dbname"]
if not _name.endswith("_test"):
    with psycopg.connect(_url, autocommit=True) as conn:
        if not conn.execute("select 1 from pg_database where datname = %s", (f"{_name}_test",)).fetchone():
            conn.execute(sql.SQL("create database {}").format(sql.Identifier(f"{_name}_test")))
    os.environ["DATABASE_URL"] = make_conninfo(_url, dbname=f"{_name}_test")
os.environ.setdefault("DEMO_PASSWORD", secrets.token_urlsafe(16))  # before any test imports app.db
os.environ["LAW_COLLECTION_PREFIX"] = "test_law"
os.environ["EMBEDDER"] = "hashing"  # never the paid one, whatever .env says
