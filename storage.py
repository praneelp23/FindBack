"""SQLite on desktop, shared PostgreSQL in production."""

import os, sqlite3
from contextlib import contextmanager
from pathlib import Path

url = os.getenv("DATABASE_URL") or os.getenv("FINDBACK_DB_DATABASE_URL")
if os.getenv("VERCEL") and not url:
    raise RuntimeError("Set DATABASE_URL to a persistent PostgreSQL database.")
if url:
    import psycopg
    from psycopg.rows import dict_row

    integrity = (sqlite3.IntegrityError, psycopg.IntegrityError)
else:
    folder = Path(os.getenv("DATA_DIR", Path(__file__).parent / "data"))
    folder.mkdir(parents=True, exist_ok=True)
    integrity = (sqlite3.IntegrityError,)


class Postgres:
    def __init__(self, con):
        self.con = con

    def execute(self, sql, args=()):
        return self.con.execute(sql.replace("?", "%s"), args)

    def executescript(self, sql):
        for statement in (
            sql.replace(" blob", " bytea")
            .replace("id integer primary key", "id bigserial primary key")
            .split(";")
        ):
            if statement.strip():
                self.con.execute(statement)


@contextmanager
def db(write=False):
    if url:
        with psycopg.connect(
            url, row_factory=dict_row, prepare_threshold=None, connect_timeout=8
        ) as con:
            if write:
                con.execute("select pg_advisory_xact_lock(928371)")
            yield Postgres(con)
        return
    con = sqlite3.connect(folder / "board.sqlite3", timeout=8)
    con.row_factory = sqlite3.Row
    try:
        con.execute("pragma foreign_keys=on")
        if write:
            con.execute("BEGIN IMMEDIATE")
        with con:
            yield con
    finally:
        con.close()
