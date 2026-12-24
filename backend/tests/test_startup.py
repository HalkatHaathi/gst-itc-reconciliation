"""Several copies of the backend start at the same moment when it is scaled out."""
from concurrent.futures import ThreadPoolExecutor

import psycopg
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
