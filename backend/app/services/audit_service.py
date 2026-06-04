from __future__ import annotations

import uuid
from datetime import UTC, datetime

from backend.app.database import get_db


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


class AuditService:

    def log(
        self,
        org_id: str | None,
        user_id: str | None,
        username: str | None,
        action: str,
        resource_type: str | None = None,
        resource_id: str | None = None,
        method: str | None = None,
        path: str | None = None,
        response_code: int | None = None,
        ip: str | None = None,
        duration_ms: int | None = None,
    ) -> None:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO audit_logs (log_id, org_id, user_id, username, action, "
                "resource_type, resource_id, request_method, request_path, "
                "response_code, ip_address, duration_ms, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    _new_id(), org_id, user_id, username, action,
                    resource_type, resource_id, method, path,
                    response_code, ip, duration_ms, _now(),
                ),
            )

    def query(
        self,
        org_id: str | None = None,
        user_id: str | None = None,
        action: str | None = None,
        limit: int = 100,
    ) -> list[dict]:
        clauses: list[str] = []
        params: list = []
        if org_id:
            clauses.append("org_id = ?")
            params.append(org_id)
        if user_id:
            clauses.append("user_id = ?")
            params.append(user_id)
        if action:
            clauses.append("action = ?")
            params.append(action)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(limit)
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM audit_logs{where} ORDER BY created_at DESC LIMIT ?",
                params,
            ).fetchall()
            return [dict(r) for r in rows]


audit_service = AuditService()
