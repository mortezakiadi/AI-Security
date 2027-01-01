"""Run an already verified SELECT on a read-only connection.

The connection is opened with the URI `file:...?mode=ro`, so SQLite itself
refuses any write even if a statement got past the verifier. That second
layer is there in case the verifier has a bug.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path


def connect_read_only(db_path):
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def run(db_path, sql):
    con = connect_read_only(db_path)
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description or []]
        return cols, cur.fetchall()
    finally:
        con.close()
