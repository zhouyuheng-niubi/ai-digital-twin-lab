from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.app.middleware.auth import get_current_user
from backend.app.services.dashboard_service import dashboard_service

router = APIRouter(prefix="/api/dashboard", tags=["数据看板"])


@router.get("/overview")
def overview(user: dict = Depends(get_current_user)):
    return dashboard_service.get_overview(user["org_id"])


@router.get("/health-distribution")
def health_distribution(user: dict = Depends(get_current_user)):
    return dashboard_service.get_health_distribution(user["org_id"])


@router.get("/alert-trend")
def alert_trend(
    days: int = Query(default=7, ge=1, le=90),
    user: dict = Depends(get_current_user),
):
    return dashboard_service.get_alert_trend(user["org_id"], days)


@router.get("/workorder-stats")
def workorder_stats(user: dict = Depends(get_current_user)):
    return dashboard_service.get_workorder_stats(user["org_id"])


@router.get("/energy")
def energy(user: dict = Depends(get_current_user)):
    return dashboard_service.get_energy_stats(user["org_id"])


@router.get("/realtime-metrics")
def realtime_metrics(user: dict = Depends(get_current_user)):
    return dashboard_service.get_realtime_metrics(user["org_id"])


@router.get("/oee-breakdown")
def oee_breakdown(user: dict = Depends(get_current_user)):
    """OEE 三因子分解 — 可用率 × 性能率 × 良品率"""
    return dashboard_service.get_oee_breakdown(user["org_id"])
