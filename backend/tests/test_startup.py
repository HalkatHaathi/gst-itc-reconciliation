"""Several copies of the backend start at the same moment when it is scaled out."""
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from app import db


def test_copies_starting_together_on_an_empty_database(monkeypatch):
    admin = db.DATABASE_URL
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute("drop database if exists boot_test")
        conn.execute("create database boot_test")
    monkeypatch.setattr(db, "DATABASE_URL", make_conninfo(admin, dbname="boot_test"))
    try:
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: db.init(), range(4)))
    finally:
        with psycopg.connect(admin, autocommit=True) as conn:
            conn.execute("drop database boot_test with (force)")


def test_demo_logins_need_a_password_from_outside(monkeypatch):
    monkeypatch.setenv("SEED_DEMO", "1")
    monkeypatch.setattr(db, "DEV_PASSWORD", None)
    with pytest.raises(RuntimeError, match="DEMO_PASSWORD"):
        db.init()
