"""The local SQLite journal shared by the lab, cohorts and imported bundles.

The schema is versioned with ``PRAGMA user_version``. Each migration runs once, inside one
write transaction, after a backup copy of any database that already holds data.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock

SCHEMA_V1 = [
    """CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, config TEXT, manifest TEXT,
       days TEXT, feed TEXT, status TEXT, error TEXT)""",
    "CREATE TABLE IF NOT EXISTS failures(run TEXT, recorded TEXT, message TEXT)",
    """CREATE TABLE IF NOT EXISTS events(run TEXT, session TEXT, phase TEXT, body TEXT,
       PRIMARY KEY(run,session,phase))""",
    """CREATE TABLE IF NOT EXISTS cohorts
       (id TEXT PRIMARY KEY, manifest TEXT, status TEXT, detail TEXT, created TEXT)""",
    """CREATE TABLE IF NOT EXISTS cohort_days
       (id TEXT, day TEXT, body TEXT, PRIMARY KEY(id,day))""",
    "CREATE TABLE IF NOT EXISTS cohort_cache (key TEXT PRIMARY KEY, body TEXT)",
    "CREATE TABLE IF NOT EXISTS cohort_timing (id TEXT, start REAL, end REAL, days INTEGER)",
    """CREATE TABLE IF NOT EXISTS cohort_calls
       (id TEXT, variant TEXT, seconds REAL, cached INTEGER, failed INTEGER,
        tokens_in INTEGER, tokens_out INTEGER, gpu_bytes INTEGER)""",
    "CREATE TABLE IF NOT EXISTS cohort_reviews (id TEXT PRIMARY KEY, body TEXT)",
    "CREATE TABLE IF NOT EXISTS cohort_log (id TEXT, at TEXT, message TEXT)",
    "CREATE TABLE IF NOT EXISTS imported_cohorts (id TEXT PRIMARY KEY, source TEXT, payload TEXT)",
]


def _v1(db):
    """Schema of the first release. Idempotent, so databases created before versioning pass."""
    for statement in SCHEMA_V1:
        db.execute(statement)


def _v2(db):
    """Store each frozen feed once, keyed by its digest; runs keep only the digest."""
    from .tape import digest

    db.execute("CREATE TABLE IF NOT EXISTS feeds (sha TEXT PRIMARY KEY, body TEXT NOT NULL)")
    for row in db.execute("SELECT id, feed FROM runs").fetchall():
        body = row[1]
        if body is None or len(body) == 64 and not body.startswith("{"):
            continue
        sha = digest(json.loads(body))
        db.execute("INSERT OR IGNORE INTO feeds VALUES(?,?)", (sha, body))
        db.execute("UPDATE runs SET feed=? WHERE id=?", (sha, row[0]))
    columns = {r[1] for r in db.execute("PRAGMA table_info(imported_cohorts)")}
    if "verified" not in columns:
        # Bundles from an older protocol are kept, but flagged as not re-verified.
        db.execute("ALTER TABLE imported_cohorts ADD COLUMN verified INTEGER NOT NULL DEFAULT 1")


MIGRATIONS = [_v1, _v2]
_ready: set[Path] = set()


def path() -> Path:
    return Path(
        os.environ.get("MARKETGPT_LAB_DB", Path.home() / ".marketgpt" / "lab.sqlite3")
    ).absolute()


def lock(name: str) -> FileLock:
    """Cross-process lock next to the database (one GPU slot, one worker per run)."""
    folder = path().parent
    folder.mkdir(parents=True, exist_ok=True)
    return FileLock(folder / f"marketgpt-{name}.lock")


def migrate(target: Path) -> int:
    existed = target.exists() and target.stat().st_size > 0
    db = sqlite3.connect(target, timeout=180, isolation_level=None)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version >= len(MIGRATIONS):
            return version
        if existed:
            backup = sqlite3.connect(target.with_name(f"{target.name}.v{version}.bak"))
            with backup:
                db.backup(backup)
            backup.close()
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]  # another process may win
        for migration in MIGRATIONS[version:]:
            migration(db)
        db.execute(f"PRAGMA user_version={len(MIGRATIONS)}")
        db.execute("COMMIT")
        return len(MIGRATIONS)
    finally:
        db.close()


@contextmanager
def database(write=True):
    """One transaction. Writers take the lock immediately; readers see a stable snapshot."""
    target = path()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target not in _ready or not target.exists():
        migrate(target)
        _ready.add(target)
    db = sqlite3.connect(target, timeout=180, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.execute("COMMIT")
    finally:
        db.close()  # an open transaction is rolled back
