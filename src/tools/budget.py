"""Reserve calls before network I/O, shared across local processes and restarts."""

import sqlite3
from contextlib import closing
from pathlib import Path

LIMIT = 25
DB = Path(__file__).resolve().parents[2] / ".adzuna.sqlite3"


class BudgetExhausted(Exception):
    pass


def remaining(*, reserve=False):
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS calls (at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        left = LIMIT - db.execute("SELECT count(*) FROM calls").fetchone()[0]
        if reserve:
            if left <= 0:
                raise BudgetExhausted("Local Adzuna call limit reached")
            db.execute("INSERT INTO calls DEFAULT VALUES")
            left -= 1
        return max(0, left)
