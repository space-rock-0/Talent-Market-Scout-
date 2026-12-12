"""Local, persistent safety cap for scarce Adzuna API hits."""

import os
import sqlite3
import time
from pathlib import Path


def reserve_adzuna_hit() -> None:
    directory = Path(os.getenv("SCOUT_DATA_DIR", "data"))
    directory.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(directory / "adzuna_quota.sqlite", timeout=10)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE IF NOT EXISTS hits (at REAL NOT NULL)")
        now = time.time()
        connection.execute("DELETE FROM hits WHERE at < ?", (now - 31 * 86400,))
        limits = (
            (60, int(os.getenv("SCOUT_ADZUNA_MINUTE_LIMIT", "4"))),
            (86400, int(os.getenv("SCOUT_ADZUNA_DAY_LIMIT", "20"))),
            (31 * 86400, int(os.getenv("SCOUT_ADZUNA_MONTH_LIMIT", "20"))),
        )
        for window, limit in limits:
            used = connection.execute(
                "SELECT COUNT(*) FROM hits WHERE at >= ?", (now - window,)
            ).fetchone()[0]
            if used >= limit:
                connection.rollback()
                raise RuntimeError("Adzuna local quota guard blocked an additional API hit")
        connection.execute("INSERT INTO hits (at) VALUES (?)", (now,))
        connection.commit()
    finally:
        connection.close()
