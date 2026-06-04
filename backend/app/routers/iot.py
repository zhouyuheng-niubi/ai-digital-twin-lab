from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import APIKeyHeader

from backend.app.config import API_KEY
from backend.app.middleware.auth import get_current_user
from backend.app.schemas.common import IoTIngest, TelemetryPoint
from backend.app.services.iot_service import iot_service

router = APIRouter(prefix="/api/iot", tags=["IoT数据"])

api_key_header = <REDACTED_CREDENTIAL>


async def _optional_user(request: Request) -> Optional[dict]:
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    try:
        return await get_current_user(request)
    except HTTPException:
        return None


@router.post("/ingest")
def ingest_telemetry(
    body: IoTIngest,
    api_key: Optional[str] = Depends(api_key_header),
    user: Optional[dict] = Depends(_optional_user),
):
    valid_key = api_key and api_key == API_KEY
    if not valid_key and not user:
        raise HTTPException(status_code=401, detail="authentication required")
    count = iot_service.ingest(body.asset_id, body.source, body.telemetry)
    return {"written": count, "asset_id": body.asset_id}


@router.get("/telemetry", response_model=list[TelemetryPoint])
def query_telemetry(
    asset_id: str = Query(...),
    metric: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    user: dict = Depends(get_current_user),
):
    return iot_service.query(asset_id=asset_id, metric=metric, limit=limit)


@router.get("/telemetry/latest")
def latest_telemetry(
    asset_id: str = Query(...),
    user: dict = Depends(get_current_user),
):
    return iot_service.query_latest(asset_id)
