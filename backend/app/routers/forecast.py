from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.middleware.auth import get_current_user
from backend.app.services.forecast_service import forecast_service

router = APIRouter(prefix="/api/forecast", tags=["预测分析"])


@router.get("/health/{asset_id}")
def health_forecast(asset_id: str, days: int = Query(default=30, ge=7, le=90), user: dict = Depends(get_current_user)):
    try:
        return forecast_service.health_forecast(asset_id, days)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="asset not found") from exc


@router.get("/fault-matrix")
def fault_matrix(user: dict = Depends(get_current_user)):
    return forecast_service.fault_probability_matrix(user["org_id"])
