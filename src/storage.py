"""Local single-workspace storage. Never persist API credentials."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, UTC
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / ".scout.sqlite3"


def query(statement, args=()):
    with closing(sqlite3.connect(DB, timeout=10)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS documents (kind TEXT, key TEXT, data TEXT, PRIMARY KEY(kind,key))"
        )
        return db.execute(statement, args).fetchall()


def put(kind, key, value):
    query(
        "INSERT OR REPLACE INTO documents VALUES(?,?,?)", (kind, key, json.dumps(value))
    )


def get(kind, key, default=None):
    rows = query("SELECT data FROM documents WHERE kind=? AND key=?", (kind, key))
    return json.loads(rows[0][0]) if rows else default


def history():
    runs = [
        json.loads(r[0])
        for r in query("SELECT data FROM documents WHERE kind='run' ORDER BY rowid")
    ]
    for run in runs:
        if run["phase"] in ("queued", "running"):
            run.update(
                phase="interrupted",
                pause=None,
                error="Session interrupted. Start again to reuse recent listings.",
            )
    return {r["id"]: r for r in runs}


def cached(key, kind="page"):
    entry = get(kind, key)
    if (
        entry
        and (datetime.now(UTC) - datetime.fromisoformat(entry["at"])).total_seconds()
        < 86400
    ):
        return entry


def model_key(schema, prompt):
    """Invalidate cached inference on changes to prompt, schema or model."""
    import hashlib
    import os

    return hashlib.sha256(
        json.dumps(
            [
                schema.model_json_schema(),
                os.getenv("LLM_MODEL"),
                os.getenv("FALLBACK_MODEL"),
                prompt,
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()


def read_model(kind, key, schema):
    try:
        entry = cached(key, kind)
        if entry:
            return schema.model_validate(entry["value"])
    except (ValueError, KeyError, TypeError, sqlite3.Error):
        return None


def save_model(kind, key, value):
    try:
        put(kind, key, dict(at=datetime.now(UTC).isoformat(), value=value.model_dump()))
    except sqlite3.Error:
        pass  # Cache writes must never block a completed result.
