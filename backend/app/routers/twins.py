from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.middleware.auth import get_current_user
from backend.app.schemas.twin import TwinOverview, TwinSnapshot
from backend.app.services.twin_service import twin_service

router = APIRouter(prefix="/api/twins", tags=["数字孪生"])


@router.get("/overview", response_model=TwinOverview)
def get_overview(user: dict = Depends(get_current_user)):
    return twin_service.get_overview(user["org_id"])


@router.get("/{asset_id}/snapshot", response_model=TwinSnapshot)
def get_snapshot(asset_id: str, user: dict = Depends(get_current_user)):
    try:
        return twin_service.get_snapshot(asset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="asset not found") from exc


@router.post("/{asset_id}/sync", response_model=TwinSnapshot)
def force_sync(asset_id: str, user: dict = Depends(get_current_user)):
    twin_service.sync_simulated(asset_id)
    return twin_service.get_snapshot(asset_id)


@router.get("/topology")
def get_topology(user: dict = Depends(get_current_user)):
    return twin_service.get_topology(user["org_id"])


@router.get("/time-travel")
def time_travel(timestamp: str, user: dict = Depends(get_current_user)):
    """回放历史时刻的全厂设备状态 — 数字孪生时间旅行"""
    return twin_service.get_time_travel(user["org_id"], timestamp)


@router.get("/{asset_id}/history-snapshot")
def history_snapshot(asset_id: str, timestamp: str, user: dict = Depends(get_current_user)):
    """获取单台设备在历史时刻的快照"""
    return twin_service.get_historical_snapshot(asset_id, timestamp)
