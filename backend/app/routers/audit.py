from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.app.middleware.auth import require_permission
from backend.app.services.audit_service import audit_service

router = APIRouter(prefix="/api/audit", tags=["审计日志"])


@router.get("/")
def query_audit_logs(
    user_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    caller: dict = Depends(require_permission("audit:read")),
):
    return audit_service.query(
        org_id=caller["org_id"],
        user_id=user_id,
        action=action,
        limit=limit,
    )
