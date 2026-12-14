"""Local, persistent safety cap for scarce Adzuna API hits."""

import os
import hashlib
import sqlite3
import time
from pathlib import Path


def adzuna_quota_status() -> dict[str, object]:
    """Read the local quota without reserving or exposing a credential."""
    credential = f"{os.getenv('ADZUNA_APP_ID', '')}:{os.getenv('ADZUNA_APP_KEY', '')}"
    path = Path(os.getenv("SCOUT_DATA_DIR", "data")) / "adzuna_quota.sqlite"
    windows = ((60, "minute", "SCOUT_ADZUNA_MINUTE_LIMIT", 4),
               (86400, "day", "SCOUT_ADZUNA_DAY_LIMIT", 20),
               (31 * 86400, "month", "SCOUT_ADZUNA_MONTH_LIMIT", 20))
    now = time.time()
    if not path.exists():
        return {"available": True, "blocked_until": None, "window": None}
    with sqlite3.connect(path, timeout=2) as connection:
        try:
            hits = [row[0] for row in connection.execute(
                "SELECT at FROM hits WHERE credential_id = ? AND at >= ?",
                (hashlib.sha256(credential.encode()).hexdigest(), now - 31 * 86400),
            )]
        except sqlite3.OperationalError:
            return {"available": True, "blocked_until": None, "window": None}
    blocks = []
    for seconds, name, variable, default in windows:
        current = sorted(hit for hit in hits if hit >= now - seconds)
        limit = max(1, int(os.getenv(variable, str(default))))
        if len(current) >= limit:
            blocks.append((current[-limit] + seconds, name))
    if not blocks:
        return {"available": True, "blocked_until": None, "window": None}
    until, name = max(blocks)
    return {"available": False, "blocked_until": int(until), "window": name}


def reserve_adzuna_hit() -> None:
    credential = f"{os.getenv('ADZUNA_APP_ID', '')}:{os.getenv('ADZUNA_APP_KEY', '')}"
    credential_id = hashlib.sha256(credential.encode()).hexdigest()
    directory = Path(os.getenv("SCOUT_DATA_DIR", "data"))
    directory.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(directory / "adzuna_quota.sqlite", timeout=10)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE IF NOT EXISTS hits (at REAL NOT NULL)")
        columns = {row[1] for row in connection.execute("PRAGMA table_info(hits)")}
        if "credential_id" not in columns:
            # Existing hits belong to an unknown previous credential. Keep
            # them for audit without charging a newly configured account.
            connection.execute("ALTER TABLE hits ADD COLUMN credential_id TEXT NOT NULL DEFAULT 'legacy'")
        now = time.time()
        connection.execute("DELETE FROM hits WHERE at < ?", (now - 31 * 86400,))
        limits = (
            (60, int(os.getenv("SCOUT_ADZUNA_MINUTE_LIMIT", "4"))),
            (86400, int(os.getenv("SCOUT_ADZUNA_DAY_LIMIT", "20"))),
            (31 * 86400, int(os.getenv("SCOUT_ADZUNA_MONTH_LIMIT", "20"))),
        )
        for window, limit in limits:
            used = connection.execute(
                "SELECT COUNT(*) FROM hits WHERE at >= ? AND credential_id = ?",
                (now - window, credential_id),
            ).fetchone()[0]
            if used >= limit:
                connection.rollback()
                raise RuntimeError("Adzuna local quota guard blocked an additional API hit")
        connection.execute("INSERT INTO hits (at, credential_id) VALUES (?, ?)",
                           (now, credential_id))
        connection.commit()
    finally:
        connection.close()
