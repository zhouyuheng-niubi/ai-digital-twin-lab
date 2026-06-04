from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from backend.app.schemas import TelemetryPoint, WorkOrder, WorkOrderCreate


class StorageService:
    def __init__(self) -> None:
        db_path = Path(__file__).resolve().parents[2] / "data" / "platform.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.lock = Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    asset_id TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    source TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS workorders (
                    workorder_id TEXT PRIMARY KEY,
                    asset_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_alert_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def ingest_telemetry(self, asset_id: str, source: str, points: list[TelemetryPoint]) -> int:
        rows = [
            (asset_id, p.metric, p.value, p.unit, p.ts.isoformat(), source)
            for p in points
        ]
        with self.lock, self._connect() as conn:
            conn.executemany(
                "INSERT INTO telemetry(asset_id, metric, value, unit, ts, source) VALUES(?,?,?,?,?,?)",
                rows,
            )
        return len(rows)

    def query_telemetry(self, asset_id: str, metric: str | None = None, limit: int = 50) -> list[TelemetryPoint]:
        sql = "SELECT metric, value, unit, ts FROM telemetry WHERE asset_id = ?"
        args: list[object] = [asset_id]
        if metric:
            sql += " AND metric = ?"
            args.append(metric)
        sql += " ORDER BY ts DESC LIMIT ?"
        args.append(limit)

        with self._connect() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [
            TelemetryPoint(
                metric=row["metric"],
                value=row["value"],
                unit=row["unit"],
                ts=datetime.fromisoformat(row["ts"]),
            )
            for row in rows
        ]

    def create_workorder(self, workorder_id: str, payload: WorkOrderCreate) -> WorkOrder:
        now = datetime.now(UTC).isoformat()
        with self.lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workorders(workorder_id, asset_id, title, description, severity, status, source_alert_id, created_at, updated_at)
                VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    workorder_id,
                    payload.asset_id,
                    payload.title,
                    payload.description,
                    payload.severity,
                    "open",
                    payload.source_alert_id,
                    now,
                    now,
                ),
            )
        return self.get_workorder(workorder_id)

    def update_workorder_status(self, workorder_id: str, status: str) -> WorkOrder:
        now = datetime.now(UTC).isoformat()
        with self.lock, self._connect() as conn:
            conn.execute(
                "UPDATE workorders SET status = ?, updated_at = ? WHERE workorder_id = ?",
                (status, now, workorder_id),
            )
        return self.get_workorder(workorder_id)

    def list_workorders(self, asset_id: str | None = None) -> list[WorkOrder]:
        sql = "SELECT * FROM workorders"
        args: list[object] = []
        if asset_id:
            sql += " WHERE asset_id = ?"
            args.append(asset_id)
        sql += " ORDER BY updated_at DESC"

        with self._connect() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [self._row_to_workorder(row) for row in rows]

    def get_workorder(self, workorder_id: str) -> WorkOrder:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM workorders WHERE workorder_id = ?",
                (workorder_id,),
            ).fetchone()
        if row is None:
            raise KeyError("workorder not found")
        return self._row_to_workorder(row)

    @staticmethod
    def _row_to_workorder(row: sqlite3.Row) -> WorkOrder:
        return WorkOrder(
            workorder_id=row["workorder_id"],
            asset_id=row["asset_id"],
            title=row["title"],
            description=row["description"],
            severity=row["severity"],
            status=row["status"],
            source_alert_id=row["source_alert_id"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )


storage_service = StorageService()
