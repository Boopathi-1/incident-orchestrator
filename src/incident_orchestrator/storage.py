"""SQLite checkpoint store for stateful incident execution & replay."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .models import IncidentRecord, utc_now_iso


class IncidentStore:
    """Thread-safe SQLite repository storing incident state & checkpoints."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    incident_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS checkpoints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL,
                    step_index INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL
                );
                """
            )

    def save(self, record: IncidentRecord, checkpoint_step: int | None = None) -> None:
        """Persist current incident record and optionally append an immutable checkpoint."""
        record.updated_at = utc_now_iso()
        payload = record.model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO incidents (incident_id, status, created_at, updated_at, payload_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(incident_id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    payload_json = excluded.payload_json;
                """,
                (
                    record.incident_id,
                    record.status.value,
                    record.created_at,
                    record.updated_at,
                    payload,
                ),
            )
            if checkpoint_step is not None:
                conn.execute(
                    """
                    INSERT INTO checkpoints (incident_id, step_index, status, created_at, snapshot_json)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (
                        record.incident_id,
                        checkpoint_step,
                        record.status.value,
                        record.updated_at,
                        payload,
                    ),
                )

    def get(self, incident_id: str) -> IncidentRecord | None:
        """Fetch an incident by ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM incidents WHERE incident_id = ?;",
                (incident_id,),
            ).fetchone()
        if row is None:
            return None
        return IncidentRecord.model_validate_json(row["payload_json"])

    def list_all(self) -> list[IncidentRecord]:
        """List all incidents ordered newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM incidents ORDER BY created_at DESC;"
            ).fetchall()
        return [IncidentRecord.model_validate_json(r["payload_json"]) for r in rows]

    def get_checkpoints(self, incident_id: str) -> list[dict]:
        """Return chronological execution checkpoints for replay/audit."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT step_index, status, created_at, snapshot_json
                FROM checkpoints
                WHERE incident_id = ?
                ORDER BY id ASC;
                """,
                (incident_id,),
            ).fetchall()
        return [
            {
                "step_index": r["step_index"],
                "status": r["status"],
                "created_at": r["created_at"],
                "snapshot": json.loads(r["snapshot_json"]),
            }
            for r in rows
        ]
