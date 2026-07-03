from __future__ import annotations
import sqlite3
import threading
import time
from pathlib import Path
from typing import Iterable


SCHEMA = """
CREATE TABLE IF NOT EXISTS generations (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   REAL    NOT NULL,
    prompt       TEXT    NOT NULL,
    lyrics       TEXT    NOT NULL DEFAULT '',
    duration     REAL    NOT NULL,
    seed         INTEGER NOT NULL,
    audio_path   TEXT    NOT NULL,
    rating       TEXT             DEFAULT NULL,   -- 'ok' | 'no' | 'download' | NULL
    rated_at     REAL             DEFAULT NULL,
    lora_version TEXT             DEFAULT NULL,   -- adapter used when this was generated
    used_in_run  TEXT             DEFAULT NULL    -- training run id that consumed this row
);

CREATE INDEX IF NOT EXISTS idx_rating ON generations(rating);
CREATE INDEX IF NOT EXISTS idx_used   ON generations(used_in_run);

CREATE TABLE IF NOT EXISTS training_runs (
    run_id       TEXT PRIMARY KEY,
    started_at   REAL NOT NULL,
    finished_at  REAL,
    positives    INTEGER NOT NULL,
    status       TEXT NOT NULL,                    -- 'running' | 'ok' | 'failed'
    lora_path    TEXT,
    notes        TEXT
);
"""


class PreferenceStore:
    """Thread-safe SQLite store for generations + ratings + training runs."""

    def __init__(self, db_path: Path):
        self._path = db_path
        self._lock = threading.Lock()
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as c:
            c.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self._path, timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        return c

    # ---- writes ----------------------------------------------------------

    def record_generation(
        self,
        prompt: str,
        lyrics: str,
        duration: float,
        seed: int,
        audio_path: Path,
        lora_version: str | None,
    ) -> int:
        with self._lock, self._connect() as c:
            cur = c.execute(
                "INSERT INTO generations "
                "(created_at, prompt, lyrics, duration, seed, audio_path, lora_version) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (time.time(), prompt, lyrics, duration, seed, str(audio_path), lora_version),
            )
            return cur.lastrowid

    def rate(self, gen_id: int, rating: str) -> None:
        assert rating in ("ok", "no", "download")
        with self._lock, self._connect() as c:
            c.execute(
                "UPDATE generations SET rating = ?, rated_at = ? WHERE id = ?",
                (rating, time.time(), gen_id),
            )

    def mark_used(self, ids: Iterable[int], run_id: str) -> None:
        ids = list(ids)
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        with self._lock, self._connect() as c:
            c.execute(
                f"UPDATE generations SET used_in_run = ? WHERE id IN ({placeholders})",
                (run_id, *ids),
            )

    def start_run(self, run_id: str, positives: int) -> None:
        with self._lock, self._connect() as c:
            c.execute(
                "INSERT INTO training_runs (run_id, started_at, positives, status) "
                "VALUES (?, ?, ?, 'running')",
                (run_id, time.time(), positives),
            )

    def finish_run(self, run_id: str, status: str, lora_path: str | None, notes: str = "") -> None:
        with self._lock, self._connect() as c:
            c.execute(
                "UPDATE training_runs SET finished_at = ?, status = ?, lora_path = ?, notes = ? "
                "WHERE run_id = ?",
                (time.time(), status, lora_path, notes, run_id),
            )

    # ---- reads -----------------------------------------------------------

    def unused_positives(self) -> list[sqlite3.Row]:
        with self._connect() as c:
            return list(c.execute(
                "SELECT * FROM generations WHERE rating = 'ok' AND used_in_run IS NULL "
                "ORDER BY rated_at ASC"
            ))

    def counts(self) -> dict[str, int]:
        with self._connect() as c:
            rows = c.execute(
                "SELECT rating, COUNT(*) AS n FROM generations "
                "WHERE rating IS NOT NULL GROUP BY rating"
            ).fetchall()
        out = {"ok": 0, "no": 0, "download": 0}
        for r in rows:
            out[r["rating"]] = r["n"]
        return out

    def last_run(self) -> sqlite3.Row | None:
        with self._connect() as c:
            return c.execute(
                "SELECT * FROM training_runs ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
