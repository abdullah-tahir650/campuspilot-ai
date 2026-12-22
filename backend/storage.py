"""Common SQL operations for local SQLite and hosted PostgreSQL."""
import os
import sqlite3
from contextlib import contextmanager

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

URL = os.getenv("DATABASE_URL", "").strip()
if os.getenv("RENDER") and not URL:
    raise RuntimeError("Set DATABASE_URL to a persistent PostgreSQL database.")


class Connection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, query, params=()):
        if URL:
            query = query.replace("?", "%s")
        return self.raw.execute(query, params)


@contextmanager
def connect(path, *, tasks=False, initialize=False):
    if URL:
        with psycopg.connect(URL, connect_timeout=12, prepare_threshold=None,
                             row_factory=dict_row if tasks else None) as conn:
            if tasks:
                # Only server-generated integer account IDs select a task schema.
                schema = sql.Identifier(f"student_{int(path)}")
                if initialize:
                    conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(schema))
                conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(schema))
            yield Connection(conn)
    else:
        conn = sqlite3.connect(path)
        try:
            if tasks:
                conn.row_factory = sqlite3.Row
            with conn:
                yield Connection(conn)
        finally:
            conn.close()
