import sqlite3

import pytest

from src.tools.adzuna_quota import reserve_adzuna_hit


def test_quota_is_persistent_and_blocks_before_extra_hit(tmp_path, monkeypatch):
    monkeypatch.setenv("SCOUT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SCOUT_ADZUNA_MINUTE_LIMIT", "2")
    reserve_adzuna_hit()
    reserve_adzuna_hit()
    with pytest.raises(RuntimeError, match="quota guard"):
        reserve_adzuna_hit()
    connection = sqlite3.connect(tmp_path / "adzuna_quota.sqlite")
    try:
        assert connection.execute("SELECT COUNT(*) FROM hits").fetchone()[0] == 2
    finally:
        connection.close()
