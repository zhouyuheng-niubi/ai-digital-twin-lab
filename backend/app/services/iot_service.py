from __future__ import annotations

import uuid
from datetime import UTC, datetime

from backend.app.database import get_db
from backend.app.schemas.common import TelemetryPoint


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


class IoTService:

    def ingest(
        self,
        asset_id: str,
        source: str,
        points: list[TelemetryPoint],
    ) -> int:
        with get_db() as conn:
            count = 0
            for p in points:
                conn.execute(
                    "INSERT INTO telemetry (asset_id, metric, value, unit, ts, source) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (asset_id, p.metric, p.value, p.unit, p.ts.isoformat(), source),
                )
                count += 1
            return count

    def query(
        self,
        asset_id: str,
        metric: str | None = None,
        limit: int = 50,
    ) -> list[TelemetryPoint]:
        clauses = ["asset_id = ?"]
        params: list = [asset_id]
        if metric:
            clauses.append("metric = ?")
            params.append(metric)
        where = " AND ".join(clauses)
        params.append(limit)
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM telemetry WHERE {where} ORDER BY ts DESC LIMIT ?",
                params,
            ).fetchall()
            return [
                TelemetryPoint(
                    metric=r["metric"], value=r["value"],
                    unit=r["unit"], ts=r["ts"],
                )
                for r in rows
            ]

    def query_latest(self, asset_id: str) -> dict[str, TelemetryPoint]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT t1.* FROM telemetry t1 "
                "INNER JOIN (SELECT metric, MAX(ts) as max_ts FROM telemetry "
                "WHERE asset_id = ? GROUP BY metric) t2 "
                "ON t1.metric = t2.metric AND t1.ts = t2.max_ts "
                "WHERE t1.asset_id = ?",
                (asset_id, asset_id),
            ).fetchall()
            result: dict[str, TelemetryPoint] = {}
            for r in rows:
                result[r["metric"]] = TelemetryPoint(
                    metric=r["metric"], value=r["value"],
                    unit=r["unit"], ts=r["ts"],
                )
            return result

    def query_aggregate(
        self,
        asset_id: str,
        metric: str,
        interval: str = "1h",
        start: str | None = None,
        end: str | None = None,
    ) -> list[dict]:
        interval_map = {
            "1m": "%Y-%m-%dT%H:%M",
            "5m": "%Y-%m-%dT%H:%M",
            "1h": "%Y-%m-%dT%H",
            "1d": "%Y-%m-%d",
        }
        fmt = interval_map.get(interval, "%Y-%m-%dT%H")

        clauses = ["asset_id = ?", "metric = ?"]
        params: list = [asset_id, metric]
        if start:
            clauses.append("ts >= ?")
            params.append(start)
        if end:
            clauses.append("ts <= ?")
            params.append(end)
        where = " AND ".join(clauses)

        with get_db() as conn:
            rows = conn.execute(
                f"SELECT strftime('{fmt}', ts) as bucket, "
                f"AVG(value) as avg_val, MIN(value) as min_val, "
                f"MAX(value) as max_val, COUNT(*) as cnt "
                f"FROM telemetry WHERE {where} "
                f"GROUP BY bucket ORDER BY bucket",
                params,
            ).fetchall()
            return [
                {
                    "bucket": r["bucket"],
                    "avg": round(r["avg_val"], 2) if r["avg_val"] else 0,
                    "min": round(r["min_val"], 2) if r["min_val"] else 0,
                    "max": round(r["max_val"], 2) if r["max_val"] else 0,
                    "count": r["cnt"],
                }
                for r in rows
            ]


iot_service = IoTService()
